require "digest"
require "json"

# Sets up what fastlane has no action for, through the App Store Connect API: where the app is sold, its price, and
# the one-time in-app purchases of the StoreKit configuration file (ids, names, descriptions, prices, and the App
# Review screenshot named after each product id in the review screenshot folder).
# Only creates what is missing and never deletes or reprices: a product id can never be changed or reused, and a
# price change belongs in App Store Connect's price schedule, where its start date is chosen.
class StoreSetup
  BASE_TERRITORY = "USA".freeze
  # StoreKit configuration locale → App Store Connect locale.
  LOCALES = {
    "en_US" => "en-US", "en_GB" => "en-GB", "zh_TW" => "zh-Hant", "zh_HK" => "zh-Hant", "zh_CN" => "zh-Hans",
    "ja" => "ja", "ja_JP" => "ja", "ko" => "ko", "ko_KR" => "ko"
  }.freeze
  # App Store Connect's limits for an in-app purchase's localized name and description.
  NAME_LENGTH = 2..30
  DESCRIPTION_LENGTH = 0..45

  def initialize(client:, uploader:, storekit_path:, review_screenshots:, excluded_territories:, app_price_usd:, ui:,
                 dry_run: false)
    @client = client
    @uploader = uploader
    @storekit_path = storekit_path
    @review_screenshots = review_screenshots
    @excluded = excluded_territories
    @app_price_usd = app_price_usd
    @ui = ui
    @dry_run = dry_run
    @products = load_products
    check_localizations
  end

  def run(app_id:)
    territories = list("v1/territories").map { |t| t["id"] }
    unknown = @excluded - territories
    @ui.user_error!("Unknown territories to exclude: #{unknown.join(', ')}") unless unknown.empty?
    sold = territories - @excluded
    @ui.message("Selling in #{sold.size} of #{territories.size} territories; not in #{@excluded.join(' ')}")

    ensure_app_availability(app_id, territories, sold)
    ensure_app_price(app_id)
    existing = list("v1/apps/#{app_id}/inAppPurchasesV2").to_h { |iap| [iap.dig("attributes", "productId"), iap] }
    @products.each { |product| sync_product(app_id, product, existing[product.fetch("productID")], sold) }
  end

  private

  # Subscriptions are not created here: a StoreKit file that has them stops the run instead of half-syncing it.
  def load_products
    return [] unless @storekit_path

    storekit = JSON.parse(File.read(@storekit_path))
    subscriptions = Array(storekit["subscriptionGroups"]) + Array(storekit["nonRenewableSubscriptions"])
    @ui.user_error!("#{@storekit_path} has subscriptions: StoreSetup only syncs one-time in-app purchases") unless subscriptions.empty?
    storekit.fetch("products")
  end

  # Before any request, so a too long text fails here and not halfway through creating the purchases.
  def check_localizations
    problems = @products.flat_map do |product|
      product.fetch("localizations").filter_map do |localization|
        name, description = localization.values_at("displayName", "description")
        where = "#{product.fetch('productID')} #{localization.fetch('locale')}"
        next "#{where}: unknown locale" unless LOCALES.key?(localization.fetch("locale"))
        next "#{where}: name #{name.length} characters, allowed #{NAME_LENGTH}" unless NAME_LENGTH.cover?(name.length)
        "#{where}: description #{description.length} characters, allowed #{DESCRIPTION_LENGTH}" unless DESCRIPTION_LENGTH.cover?(description.length)
      end
    end
    @ui.user_error!("Fix #{@storekit_path}:\n#{problems.join("\n")}") unless problems.empty?
  end

  def ensure_app_availability(app_id, territories, sold)
    return @ui.message("App availability already set; change it on the website") if holds_data?("v1/apps/#{app_id}/appAvailabilityV2")

    included = territories.map do |territory|
      { type: "territoryAvailabilities", id: "${#{territory}}",
        attributes: { available: sold.include?(territory) },
        relationships: { territory: to_one("territories", territory) } }
    end
    post("v2/appAvailabilities", data: {
      type: "appAvailabilities",
      attributes: { availableInNewTerritories: false },
      relationships: {
        app: to_one("apps", app_id),
        territoryAvailabilities: { data: included.map { |t| { type: t[:type], id: t[:id] } } }
      }
    }, included: included)
  end

  def ensure_app_price(app_id)
    return @ui.message("App price already set") if holds_data?("v1/appPriceSchedules/#{app_id}/manualPrices?limit=1")

    point = list("v1/apps/#{app_id}/appPricePoints", "filter[territory]" => BASE_TERRITORY)
            .find { |p| p.dig("attributes", "customerPrice").to_f == @app_price_usd.to_f } or
            @ui.user_error!("No #{BASE_TERRITORY} app price point of #{@app_price_usd}")
    post("v1/appPriceSchedules", data: {
      type: "appPriceSchedules",
      relationships: {
        app: to_one("apps", app_id),
        baseTerritory: to_one("territories", BASE_TERRITORY),
        manualPrices: { data: [{ type: "appPrices", id: "${price}" }] }
      }
    }, included: [{ type: "appPrices", id: "${price}", attributes: { startDate: nil },
                    relationships: { appPricePoint: to_one("appPricePoints", point["id"]) } }])
  end

  def sync_product(app_id, product, existing, sold)
    product_id = product.fetch("productID")
    iap = existing || post("v2/inAppPurchases", data: {
      type: "inAppPurchases",
      attributes: { name: product.fetch("referenceName"), productId: product_id,
                    inAppPurchaseType: product_type(product), familySharable: product.fetch("familyShareable") },
      relationships: { app: to_one("apps", app_id) }
    })
    return if @dry_run && existing.nil?

    sync_localizations(iap, product)
    ensure_price(iap, product)
    ensure_iap_availability(iap, sold)
    ensure_review_screenshot(iap, product_id)
  end

  def sync_localizations(iap, product)
    have = list("v2/inAppPurchases/#{iap['id']}/inAppPurchaseLocalizations").map { |l| l.dig("attributes", "locale") }
    product.fetch("localizations").each do |localization|
      locale = LOCALES.fetch(localization.fetch("locale"))
      next if have.include?(locale)

      post("v1/inAppPurchaseLocalizations", data: {
        type: "inAppPurchaseLocalizations",
        attributes: { locale: locale, name: localization.fetch("displayName"), description: localization.fetch("description") },
        relationships: { inAppPurchaseV2: to_one("inAppPurchases", iap["id"]) }
      })
    end
  end

  def ensure_price(iap, product)
    return if holds_data?("v1/inAppPurchasePriceSchedules/#{iap['id']}/manualPrices?limit=1")

    price = product.fetch("displayPrice")
    point = list("v2/inAppPurchases/#{iap['id']}/pricePoints", "filter[territory]" => BASE_TERRITORY)
            .find { |p| p.dig("attributes", "customerPrice").to_f == price.to_f } or
            @ui.user_error!("No #{BASE_TERRITORY} price point of #{price} for #{product['productID']}")
    post("v1/inAppPurchasePriceSchedules", data: {
      type: "inAppPurchasePriceSchedules",
      relationships: {
        inAppPurchase: to_one("inAppPurchases", iap["id"]),
        baseTerritory: to_one("territories", BASE_TERRITORY),
        manualPrices: { data: [{ type: "inAppPurchasePrices", id: "${price}" }] }
      }
    }, included: [{ type: "inAppPurchasePrices", id: "${price}", attributes: { startDate: nil },
                    relationships: { inAppPurchaseV2: to_one("inAppPurchases", iap["id"]),
                                     inAppPurchasePricePoint: to_one("inAppPurchasePricePoints", point["id"]) } }])
  end

  def ensure_iap_availability(iap, sold)
    return if holds_data?("v1/inAppPurchaseAvailabilities/#{iap['id']}/availableTerritories?limit=1")

    post("v1/inAppPurchaseAvailabilities", data: {
      type: "inAppPurchaseAvailabilities",
      attributes: { availableInNewTerritories: false },
      relationships: {
        inAppPurchase: to_one("inAppPurchases", iap["id"]),
        availableTerritories: { data: sold.map { |t| { type: "territories", id: t } } }
      }
    })
  end

  def ensure_review_screenshot(iap, product_id)
    path = File.join(@review_screenshots, "#{product_id}.png")
    return @ui.important("No App Review screenshot for #{product_id}: #{path}") unless File.exist?(path)
    return if holds_data?("v2/inAppPurchases/#{iap['id']}/appStoreReviewScreenshot")

    bytes = File.binread(path)
    screenshot = post("v1/inAppPurchaseAppStoreReviewScreenshots", data: {
      type: "inAppPurchaseAppStoreReviewScreenshots",
      attributes: { fileName: File.basename(path), fileSize: bytes.bytesize },
      relationships: { inAppPurchaseV2: to_one("inAppPurchases", iap["id"]) }
    })
    return if @dry_run

    @uploader.upload(screenshot.dig("attributes", "uploadOperations"), bytes)
    @client.patch("v1/inAppPurchaseAppStoreReviewScreenshots/#{screenshot['id']}", data: {
      type: "inAppPurchaseAppStoreReviewScreenshots", id: screenshot["id"],
      attributes: { uploaded: true, sourceFileChecksum: Digest::MD5.hexdigest(bytes) }
    })
  end

  def product_type(product)
    { "NonConsumable" => "NON_CONSUMABLE", "Consumable" => "CONSUMABLE" }.fetch(product.fetch("type"))
  end

  def list(path, params = {})
    items = []
    url = path
    query = params.merge(limit: 200)
    loop do
      body = @client.get(url, query).body
      items.concat(body.fetch("data"))
      url = body.dig("links", "next") or break
      query = nil
    end
    items
  end

  # Not a relationship endpoint: for an app that has none, appPriceSchedule still answers an id (the app's own) and
  # appAvailabilityV2 answers 404. Reading what the resource holds tells set from unset: NOT_FOUND means unset.
  def holds_data?(path)
    response = @client.raw_request(:get, path)
    body = response.body
    return false if response.status == 404 && body.is_a?(Hash) && Array(body["errors"]).all? { |e| e["code"] == "NOT_FOUND" }
    @ui.user_error!("GET #{path} answered #{response.status}: #{body}") unless response.status == 200 && body.is_a?(Hash)

    data = body["data"]
    data.is_a?(Array) ? data.any? : !data.nil?
  end

  def post(path, body)
    label = "POST #{path} #{body.dig(:data, :attributes)&.slice(:productId, :locale, :fileName)&.values&.join(' ')}".strip
    if @dry_run
      @ui.message("[dry run] #{label}")
      return { "id" => "dry-run" }
    end
    @ui.message(label)
    @client.post(path, body).body.fetch("data")
  end

  def to_one(type, id)
    { data: { type: type, id: id } }
  end
end
