require "json"

# Syncs fastlane/game_center/config.json to the app's Game Center in App Store Connect (v2 API; v1 is deprecated).
# Creates and updates, never deletes: an achievement or leaderboard id can never be changed or reused once live.
# Text and images change only on a version in PREPARE_FOR_SUBMISSION; a version sent to review or live is skipped.
class GameCenterSync
  EDITABLE_STATE = "PREPARE_FOR_SUBMISSION".freeze
  FINISHED_IMAGE_STATES = %w[UPLOAD_COMPLETE COMPLETE].freeze

  def initialize(client:, uploader:, config_path:, ui:, dry_run: false)
    @client = client
    @uploader = uploader
    @config = JSON.parse(File.read(config_path))
    @dir = File.dirname(config_path)
    @ui = ui
    @dry_run = dry_run
    # App Store Connect lists achievements and leaderboards by their name in this locale.
    @reference_locale = @config.fetch("referenceLocale")
  end

  def run(app_id:, app_store_version_id:)
    detail_id = ensure_detail(app_id) or return

    achievements = by_vendor_id(list("v1/gameCenterDetails/#{detail_id}/gameCenterAchievementsV2"))
    @config.fetch("achievements").each { |spec| sync_achievement(detail_id, spec, achievements[spec.fetch("id")]) }

    leaderboards = by_vendor_id(list("v1/gameCenterDetails/#{detail_id}/gameCenterLeaderboardsV2"))
    @config.fetch("leaderboards").each { |spec| sync_leaderboard(detail_id, spec, leaderboards[spec.fetch("id")]) }

    enable_on_version(app_store_version_id)
  end

  private

  def ensure_detail(app_id)
    linked = related_id("v1/apps/#{app_id}/relationships/gameCenterDetail")
    return linked if linked

    created = post("v1/gameCenterDetails", "Game Center", data: {
      type: "gameCenterDetails",
      relationships: { app: to_one("apps", app_id) }
    })
    created && created["id"]
  end

  def sync_achievement(detail_id, spec, existing)
    id = spec.fetch("id")
    attributes = {
      referenceName: reference_name(spec),
      points: spec.fetch("points"),
      showBeforeEarned: spec.fetch("showBeforeEarned"),
      repeatable: false
    }
    if existing
      update_changed("v2/gameCenterAchievements", existing, attributes)
      achievement = existing
    else
      achievement = create_with_first_version("gameCenterAchievements", "gameCenterAchievementVersions", detail_id,
                                              attributes.merge(vendorIdentifier: id), "achievement #{id}") or return
    end

    version_id = editable_version("v2/gameCenterAchievements/#{achievement['id']}/versions", "achievement #{id}") or return
    localizations = by_locale(list("v2/gameCenterAchievementVersions/#{version_id}/localizations"))
    spec.fetch("localizations").each do |locale, text|
      localization = localizations[locale]
      if localization
        update_changed("v2/gameCenterAchievementLocalizations", localization, text)
      else
        localization = post("v2/gameCenterAchievementLocalizations", "achievement #{id} #{locale}", data: {
          type: "gameCenterAchievementLocalizations",
          attributes: text.merge("locale" => locale),
          relationships: { version: to_one("gameCenterAchievementVersions", version_id) }
        }) or next
      end
      ensure_image(localization["id"], File.join(@dir, spec.fetch("image")), "achievement #{id} #{locale} image")
    end
  end

  def sync_leaderboard(detail_id, spec, existing)
    id = spec.fetch("id")
    if existing
      update_changed("v2/gameCenterLeaderboards", existing, referenceName: reference_name(spec))
      leaderboard = existing
    else
      leaderboard = create_with_first_version("gameCenterLeaderboards", "gameCenterLeaderboardVersions", detail_id,
                                              leaderboard_attributes(spec), "leaderboard #{id}") or return
    end

    version_id = editable_version("v2/gameCenterLeaderboards/#{leaderboard['id']}/versions", "leaderboard #{id}") or return
    localizations = by_locale(list("v2/gameCenterLeaderboardVersions/#{version_id}/localizations"))
    spec.fetch("localizations").each do |locale, text|
      if localizations[locale]
        update_changed("v2/gameCenterLeaderboardLocalizations", localizations[locale], text)
      else
        post("v2/gameCenterLeaderboardLocalizations", "leaderboard #{id} #{locale}", data: {
          type: "gameCenterLeaderboardLocalizations",
          attributes: text.merge("locale" => locale),
          relationships: { version: to_one("gameCenterLeaderboardVersions", version_id) }
        })
      end
    end
  end

  # Score format, ordering and recurrence are set only on creation; change them on the website afterwards.
  def leaderboard_attributes(spec)
    attributes = {
      referenceName: reference_name(spec),
      vendorIdentifier: spec.fetch("id"),
      defaultFormatter: spec.fetch("formatter"),
      submissionType: spec.fetch("submissionType"),
      scoreSortType: spec.fetch("sortType")
    }
    recurrence = spec["recurrence"] or return attributes
    attributes.merge(
      recurrenceStartDate: recurrence.fetch("startDate"),
      recurrenceDuration: recurrence.fetch("duration"),
      recurrenceRule: recurrence.fetch("rule")
    )
  end

  # A v2 achievement or leaderboard must be created together with its first version, linked by a ${local} id.
  def create_with_first_version(type, version_type, detail_id, attributes, label)
    local_id = "${first-version}"
    post("v2/#{type}", label, data: {
      type: type,
      attributes: attributes,
      relationships: {
        gameCenterDetail: to_one("gameCenterDetails", detail_id),
        versions: { data: [{ type: version_type, id: local_id }] }
      }
    }, included: [{ type: version_type, id: local_id }])
  end

  def editable_version(path, label)
    versions = list(path)
    editable = versions.find { |version| version.dig("attributes", "state") == EDITABLE_STATE }
    return editable["id"] if editable

    states = versions.map { |version| version.dig("attributes", "state") }.join(", ")
    @ui.important("#{label} has no editable version (#{states}): text and images skipped")
    nil
  end

  def ensure_image(localization_id, path, label)
    image_id = related_id("v2/gameCenterAchievementLocalizations/#{localization_id}/relationships/image")
    if image_id
      state = get("v2/gameCenterAchievementImages/#{image_id}").dig("attributes", "assetDeliveryState", "state")
      return if FINISHED_IMAGE_STATES.include?(state)

      # An upload cut short (AWAITING_UPLOAD) or failed in processing (FAILED) never recovers: delete and upload again.
      @ui.message("#{label} is #{state}: uploading it again")
      write(:delete, "v2/gameCenterAchievementImages/#{image_id}") or return
    end

    bytes = File.binread(path)
    image = post("v2/gameCenterAchievementImages", label, data: {
      type: "gameCenterAchievementImages",
      attributes: { fileSize: bytes.bytesize, fileName: File.basename(path) },
      relationships: { localization: to_one("gameCenterAchievementLocalizations", localization_id) }
    }) or return
    @uploader.upload(image.dig("attributes", "uploadOperations"), bytes)
    write(:patch, "v2/gameCenterAchievementImages/#{image['id']}", data: {
      type: "gameCenterAchievementImages", id: image["id"], attributes: { uploaded: true }
    })
  end

  def enable_on_version(app_store_version_id)
    unless app_store_version_id
      @ui.important("No app version being edited: Game Center not enabled on a version")
      return
    end
    linked = related_id("v1/appStoreVersions/#{app_store_version_id}/relationships/gameCenterAppVersion")
    if linked
      update_changed("v1/gameCenterAppVersions", get("v1/gameCenterAppVersions/#{linked}"), enabled: true)
    else
      post("v1/gameCenterAppVersions", "Game Center on the app version", data: {
        type: "gameCenterAppVersions",
        relationships: { appStoreVersion: to_one("appStoreVersions", app_store_version_id) }
      })
    end
  end

  def reference_name(spec)
    spec.fetch("localizations").fetch(@reference_locale).fetch("name")
  end

  def update_changed(path, resource, wanted)
    current = resource.fetch("attributes", {})
    changed = wanted.to_h { |key, value| [key.to_s, value] }.reject { |key, value| current[key] == value }
    return if changed.empty?

    @ui.message("Update #{resource['type']} #{resource['id']}: #{changed.keys.join(', ')}")
    write(:patch, "#{path}/#{resource['id']}", data: { type: resource["type"], id: resource["id"], attributes: changed })
  end

  def list(path)
    items = []
    url = path
    params = { limit: 200 }
    loop do
      body = @client.get(url, params).body
      items.concat(body.fetch("data"))
      url = body.dig("links", "next") or break
      params = nil
    end
    items
  end

  def get(path)
    @client.get(path).body.fetch("data")
  end

  # An unset to-one relationship answered 200 with data null on 2026-12-21 (gameCenterDetail, gameCenterAppVersion);
  # a 404 NOT_FOUND, as appAvailabilityV2 answers, is read as unset too.
  def related_id(path)
    response = @client.raw_request(:get, path)
    body = response.body
    return nil if response.status == 404 && body.is_a?(Hash) && Array(body["errors"]).all? { |e| e["code"] == "NOT_FOUND" }
    @ui.user_error!("GET #{path} answered #{response.status}: #{body}") unless response.status == 200 && body.is_a?(Hash)

    body["data"]&.fetch("id")
  end

  # Returns the created resource, or nil in a dry run: the caller then skips what hangs off it.
  def post(path, label, body)
    if @dry_run
      @ui.message("[dry run] create #{label}")
      return nil
    end
    @ui.message("Create #{label}")
    @client.post(path, body).body.fetch("data")
  end

  def write(method, path, body = nil)
    if @dry_run
      @ui.message("[dry run] #{method.upcase} #{path}")
      return nil
    end
    method == :delete ? @client.delete(path) : @client.public_send(method, path, body)
    true
  end

  def to_one(type, id)
    { data: { type: type, id: id } }
  end

  def by_vendor_id(items)
    items.to_h { |item| [item.dig("attributes", "vendorIdentifier"), item] }
  end

  def by_locale(items)
    items.to_h { |item| [item.dig("attributes", "locale"), item] }
  end
end
