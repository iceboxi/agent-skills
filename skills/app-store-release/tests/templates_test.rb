# Runs the fastlane templates' API code against a fake App Store Connect: a new app must get every write it needs,
# an app already set up must get none, and the new app's request bodies must match Apple's OpenAPI spec.
# ASC_OPENAPI_SPEC=<openapi.oas.json> ruby tests/templates_test.rb
require "digest"
require "json"
require "minitest/autorun"
require "open3"
require "tmpdir"

TEMPLATES = File.expand_path("../templates/fastlane", __dir__)
require File.join(TEMPLATES, "store_setup")
require File.join(TEMPLATES, "game_center")

Response = Struct.new(:status, :body)

class FakeUI
  attr_reader :messages

  def initialize
    @messages = []
  end

  def message(text) = @messages << text
  def important(text) = @messages << text
  def user_error!(text) = raise(text)
end

class FakeUploader
  attr_reader :uploads

  def initialize
    @uploads = []
  end

  def upload(operations, bytes) = @uploads << [operations, bytes]
end

# Lists answer from the routes; a read of one resource answers from `reads`, or else as an unset resource does.
class FakeClient
  attr_reader :writes

  def initialize(lists:, reads: {}, unset: :not_found)
    @lists = lists
    @reads = reads
    @unset = unset
    @writes = []
    @created = 0
  end

  def get(path, _params = nil)
    route = @lists.keys.find { |pattern| pattern.match?(path) } or raise "unexpected GET #{path}"
    Response.new(200, { "data" => @lists[route] })
  end

  def raw_request(_method, path)
    found = @reads.find { |pattern, _| pattern.match?(path) }
    return Response.new(200, { "data" => found[1] }) if found
    return Response.new(200, { "data" => nil }) if @unset == :null

    Response.new(404, { "errors" => [{ "code" => "NOT_FOUND" }] })
  end

  def post(path, body)
    @writes << { "method" => "post", "path" => path, "body" => body }
    @created += 1
    Response.new(201, { "data" => { "id" => "new-#{@created}", "attributes" => { "uploadOperations" => [] } } })
  end

  def patch(path, body) = @writes << { "method" => "patch", "path" => path, "body" => body }
  def delete(path) = @writes << { "method" => "delete", "path" => path }
end

def write_json(dir, name, value)
  File.join(dir, name).tap { |path| File.write(path, JSON.generate(value)) }
end

module StoreSetupFixture
  APP = "app-1".freeze
  PRODUCT = "com.example.skin".freeze

  def storekit(dir, extra = {})
    write_json(dir, "App.storekit", {
      "products" => [{
        "productID" => PRODUCT, "referenceName" => "Skin", "type" => "NonConsumable", "familyShareable" => false,
        "displayPrice" => "1.99",
        "localizations" => [{ "locale" => "en_US", "displayName" => "Skin", "description" => "A new look." },
                            { "locale" => "zh_TW", "displayName" => "造型", "description" => "換個造型。" }]
      }],
      "subscriptionGroups" => [], "nonRenewableSubscriptions" => []
    }.merge(extra))
  end

  def store_lists(iaps:, localizations:)
    {
      %r{\Av1/territories\z} => %w[USA TWN FRA].map { |id| { "id" => id } },
      %r{\Av1/apps/#{APP}/appPricePoints\z} => [{ "id" => "free", "attributes" => { "customerPrice" => "0.0" } },
                                               { "id" => "tier1", "attributes" => { "customerPrice" => "0.99" } }],
      %r{\Av1/apps/#{APP}/inAppPurchasesV2\z} => iaps,
      %r{\Av2/inAppPurchases/[^/]+/inAppPurchaseLocalizations\z} => localizations,
      %r{\Av2/inAppPurchases/[^/]+/pricePoints\z} => [{ "id" => "iap-199", "attributes" => { "customerPrice" => "1.99" } }]
    }
  end

  def store_setup(client, dir, ui: FakeUI.new, uploader: FakeUploader.new, dry_run: false, storekit_path: nil)
    Dir.mkdir(File.join(dir, "iap_review")) unless Dir.exist?(File.join(dir, "iap_review"))
    File.binwrite(File.join(dir, "iap_review", "#{PRODUCT}.png"), "png-bytes")
    StoreSetup.new(client: client, uploader: uploader, storekit_path: storekit_path || storekit(dir),
                   review_screenshots: File.join(dir, "iap_review"), excluded_territories: %w[FRA],
                   app_price_usd: "0.99", ui: ui, dry_run: dry_run)
  end

  def new_app_store_writes(dir)
    client = FakeClient.new(lists: store_lists(iaps: [], localizations: []))
    store_setup(client, dir).run(app_id: APP)
    client.writes
  end
end

module GameCenterFixture
  APP = "app-1".freeze
  VERSION = "version-1".freeze

  def game_center_config(dir)
    config = JSON.parse(File.read(File.expand_path("../templates/game_center.example.json", __dir__)))
    Dir.mkdir(File.join(dir, "achievements")) unless Dir.exist?(File.join(dir, "achievements"))
    File.binwrite(File.join(dir, "achievements", "firstWin.jpg"), "jpg-bytes")
    [config, write_json(dir, "config.json", config)]
  end

  def editable_lists(achievements: [], leaderboards: [], achievement_localizations: [])
    editable = [{ "id" => "ver-1", "attributes" => { "state" => "PREPARE_FOR_SUBMISSION" } }]
    {
      %r{\Av1/gameCenterDetails/[^/]+/gameCenterAchievementsV2\z} => achievements,
      %r{\Av1/gameCenterDetails/[^/]+/gameCenterLeaderboardsV2\z} => leaderboards,
      %r{\Av2/gameCenter(Achievements|Leaderboards)/[^/]+/versions\z} => editable,
      %r{\Av2/gameCenterAchievementVersions/[^/]+/localizations\z} => achievement_localizations,
      %r{\Av2/gameCenterLeaderboardVersions/[^/]+/localizations\z} => []
    }
  end

  def game_center(client, config_path, uploader: FakeUploader.new, dry_run: false)
    GameCenterSync.new(client: client, uploader: uploader, config_path: config_path, ui: FakeUI.new, dry_run: dry_run)
  end

  def new_app_game_center_writes(dir, unset: :null)
    _, path = game_center_config(dir)
    client = FakeClient.new(lists: editable_lists, unset: unset)
    game_center(client, path).run(app_id: APP, app_store_version_id: VERSION)
    client.writes
  end
end

class StoreSetupTest < Minitest::Test
  include StoreSetupFixture

  def test_new_app_gets_availability_price_and_a_complete_in_app_purchase
    Dir.mktmpdir do |dir|
      uploader = FakeUploader.new
      client = FakeClient.new(lists: store_lists(iaps: [], localizations: []))
      store_setup(client, dir, uploader: uploader).run(app_id: APP)

      assert_equal [["post", "v2/appAvailabilities"], ["post", "v1/appPriceSchedules"], ["post", "v2/inAppPurchases"],
                    ["post", "v1/inAppPurchaseLocalizations"], ["post", "v1/inAppPurchaseLocalizations"],
                    ["post", "v1/inAppPurchasePriceSchedules"], ["post", "v1/inAppPurchaseAvailabilities"],
                    ["post", "v1/inAppPurchaseAppStoreReviewScreenshots"],
                    ["patch", "v1/inAppPurchaseAppStoreReviewScreenshots/new-8"]],
                   client.writes.map { |w| w.values_at("method", "path") }

      availability = client.writes[0]["body"][:included].to_h { |t| [t.dig(:relationships, :territory, :data, :id), t.dig(:attributes, :available)] }
      assert_equal({ "USA" => true, "TWN" => true, "FRA" => false }, availability)
      assert_equal "tier1", client.writes[1]["body"][:included][0].dig(:relationships, :appPricePoint, :data, :id)
      assert_equal %w[en-US zh-Hant], client.writes[3..4].map { |w| w["body"].dig(:data, :attributes, :locale) }
      assert_equal "iap-199", client.writes[5]["body"][:included][0].dig(:relationships, :inAppPurchasePricePoint, :data, :id)
      assert_equal %w[USA TWN], client.writes[6]["body"].dig(:data, :relationships, :availableTerritories, :data).map { |t| t[:id] }
      assert_equal Digest::MD5.hexdigest("png-bytes"), client.writes[8]["body"].dig(:data, :attributes, :sourceFileChecksum)
      assert_equal ["png-bytes"], uploader.uploads.map(&:last)
    end
  end

  def test_app_already_set_up_gets_no_write
    Dir.mktmpdir do |dir|
      existing = [{ "id" => "iap-1", "attributes" => { "productId" => PRODUCT } }]
      localizations = [{ "attributes" => { "locale" => "en-US" } }, { "attributes" => { "locale" => "zh-Hant" } }]
      client = FakeClient.new(lists: store_lists(iaps: existing, localizations: localizations),
                              reads: { /./ => [{ "id" => "present" }] })
      store_setup(client, dir).run(app_id: APP)

      assert_empty client.writes
    end
  end

  def test_dry_run_writes_nothing
    Dir.mktmpdir do |dir|
      uploader = FakeUploader.new
      client = FakeClient.new(lists: store_lists(iaps: [], localizations: []))
      store_setup(client, dir, uploader: uploader, dry_run: true).run(app_id: APP)

      assert_empty client.writes
      assert_empty uploader.uploads
    end
  end

  def test_app_without_in_app_purchases_needs_no_storekit_file
    client = FakeClient.new(lists: store_lists(iaps: [], localizations: []))
    StoreSetup.new(client: client, uploader: FakeUploader.new, storekit_path: nil, review_screenshots: "unused",
                   excluded_territories: [], app_price_usd: "0", ui: FakeUI.new).run(app_id: APP)

    assert_equal %w[v2/appAvailabilities v1/appPriceSchedules], client.writes.map { |w| w["path"] }
    assert_equal "free", client.writes[1]["body"][:included][0].dig(:relationships, :appPricePoint, :data, :id)
  end

  def test_storekit_file_with_subscriptions_stops_before_any_request
    Dir.mktmpdir do |dir|
      path = storekit(dir, "subscriptionGroups" => [{ "name" => "Pro" }])
      error = assert_raises(RuntimeError) { store_setup(FakeClient.new(lists: {}), dir, storekit_path: path) }
      assert_match(/subscriptions.*one-time in-app purchases/, error.message)
    end
  end
end

class GameCenterSyncTest < Minitest::Test
  include GameCenterFixture

  def test_new_app_gets_game_center_achievement_leaderboards_and_version
    Dir.mktmpdir do |dir|
      writes = new_app_game_center_writes(dir)

      assert_equal [["post", "v1/gameCenterDetails"], ["post", "v2/gameCenterAchievements"],
                    ["post", "v2/gameCenterAchievementLocalizations"], ["post", "v2/gameCenterAchievementImages"],
                    ["patch", "v2/gameCenterAchievementImages/new-4"],
                    ["post", "v2/gameCenterLeaderboards"], ["post", "v2/gameCenterLeaderboardLocalizations"],
                    ["post", "v2/gameCenterLeaderboards"], ["post", "v2/gameCenterLeaderboardLocalizations"],
                    ["post", "v1/gameCenterAppVersions"]],
                   writes.map { |w| w.values_at("method", "path") }
      assert_equal "First Win", writes[1]["body"].dig(:data, :attributes, :referenceName)
      weekly = writes[7]["body"].dig(:data, :attributes)
      assert_equal ["BEST_SCORE", "DESC", "PT168H"], weekly.values_at(:submissionType, :scoreSortType, :recurrenceDuration)
    end
  end

  def test_unset_relationship_answered_by_404_reads_as_unset
    Dir.mktmpdir do |dir|
      assert_equal new_app_game_center_writes(dir, unset: :null).map { |w| w["path"] },
                   new_app_game_center_writes(dir, unset: :not_found).map { |w| w["path"] }
    end
  end

  def test_game_center_already_in_sync_gets_no_write
    Dir.mktmpdir do |dir|
      config, path = game_center_config(dir)
      achievement = config["achievements"][0]
      text = ->(spec) { spec["localizations"]["en-US"].merge("locale" => "en-US") }
      lists = editable_lists(
        achievements: [{ "id" => "ach-1", "type" => "gameCenterAchievements",
                         "attributes" => { "vendorIdentifier" => "firstWin", "referenceName" => "First Win",
                                           "points" => 10, "showBeforeEarned" => true, "repeatable" => false } }],
        leaderboards: config["leaderboards"].map do |spec|
          { "id" => spec["id"], "type" => "gameCenterLeaderboards",
            "attributes" => { "vendorIdentifier" => spec["id"], "referenceName" => spec["localizations"]["en-US"]["name"] } }
        end,
        achievement_localizations: [{ "id" => "loc-1", "type" => "gameCenterAchievementLocalizations", "attributes" => text.(achievement) }]
      )
      client = PerLeaderboardClient.new(config, lists: lists, reads: {
        %r{relationships/gameCenterDetail\z} => { "id" => "detail-1" },
        %r{relationships/image\z} => { "id" => "img-1" },
        %r{relationships/gameCenterAppVersion\z} => { "id" => "gcv-1" }
      })
      game_center(client, path).run(app_id: APP, app_store_version_id: VERSION)

      assert_empty client.writes
    end
  end

  def test_dry_run_writes_nothing
    Dir.mktmpdir do |dir|
      _, path = game_center_config(dir)
      uploader = FakeUploader.new
      client = FakeClient.new(lists: editable_lists, unset: :null)
      game_center(client, path, uploader: uploader, dry_run: true).run(app_id: APP, app_store_version_id: VERSION)

      assert_empty client.writes
      assert_empty uploader.uploads
    end
  end
end

# Answers each leaderboard's localizations with its own text, and single-resource GETs of an app already in sync.
class PerLeaderboardClient < FakeClient
  def initialize(config, **options)
    super(**options)
    @leaderboards = config["leaderboards"]
  end

  def get(path, params = nil)
    case path
    when %r{\Av2/gameCenterLeaderboards/([^/]+)/versions\z}
      Response.new(200, { "data" => [{ "id" => "lbv-#{$1}", "attributes" => { "state" => "PREPARE_FOR_SUBMISSION" } }] })
    when %r{\Av2/gameCenterLeaderboardVersions/lbv-([^/]+)/localizations\z}
      spec = @leaderboards.find { |l| l["id"] == $1 }
      text = spec["localizations"]["en-US"].merge("locale" => "en-US")
      Response.new(200, { "data" => [{ "id" => "lbl-#{$1}", "type" => "gameCenterLeaderboardLocalizations", "attributes" => text }] })
    when %r{\Av2/gameCenterAchievementImages/}
      Response.new(200, { "data" => { "attributes" => { "assetDeliveryState" => { "state" => "COMPLETE" } } } })
    when %r{\Av1/gameCenterAppVersions/}
      Response.new(200, { "data" => { "id" => "gcv-1", "type" => "gameCenterAppVersions", "attributes" => { "enabled" => true } } })
    else
      super
    end
  end
end

class PayloadSpecTest < Minitest::Test
  include StoreSetupFixture
  include GameCenterFixture

  SPEC_URL = "https://developer.apple.com/sample-code/app-store-connect/app-store-connect-openapi-specification.zip".freeze

  def test_new_app_requests_match_the_openapi_spec
    spec = ENV["ASC_OPENAPI_SPEC"].to_s
    flunk("Set ASC_OPENAPI_SPEC to openapi.oas.json unzipped from #{SPEC_URL}") unless File.file?(spec)

    Dir.mktmpdir do |dir|
      writes = (new_app_store_writes(dir) + new_app_game_center_writes(dir)).reject { |w| w["method"] == "delete" }
      requests = write_json(dir, "requests.json", writes)
      checker = File.expand_path("../scripts/check-asc-payloads.py", __dir__)
      output, status = Open3.capture2e("python3", "-I", checker, spec, requests)
      assert status.success?, output
      assert_match(/checked #{writes.size} requests, 0 errors/, output)
    end
  end
end
