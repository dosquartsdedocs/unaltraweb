# frozen_string_literal: true

require "uri"

module Unaltraweb
  module ManualDownloads
    FIELDS = %w[visibility filename bytes sha256 product_manifest_sha256 publication_receipt_sha256].freeze
    HASH = /\A[0-9a-f]{64}\z/
    module_function

    def fail_contract
      raise Jekyll::Errors::FatalException, "Invalid external manual download catalogue; no private URL or local PDF fallback"
    end

    def validate_entry(entry)
      fail_contract unless entry.is_a?(Hash) && %w[public private].include?(entry["visibility"])
      public_entry = entry["visibility"] == "public"
      fail_contract unless entry.keys.sort == (FIELDS + (public_entry ? ["url"] : [])).sort
      filename = entry["filename"]
      fail_contract unless filename.is_a?(String) && filename.end_with?(".pdf") &&
                           filename == filename.strip && filename == filename.unicode_normalize(:nfc) &&
                           !filename.match?(%r{[/\\:%$*?\[\]{}<>"|\p{C}]}) && !filename.start_with?("~") &&
                           !/\A(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?\z/i.match?(filename)
      fail_contract unless entry["bytes"].is_a?(Integer) && entry["bytes"].positive? && entry["bytes"] < 2**31
      %w[sha256 product_manifest_sha256 publication_receipt_sha256].each do |field|
        fail_contract unless entry[field].is_a?(String) && HASH.match?(entry[field])
      end
      if public_entry
        url = entry["url"]
        fail_contract unless url.is_a?(String) && !url.match?(/[\s\x00-\x1f]/)
        uri = URI.parse(url)
        fail_contract unless uri.is_a?(URI::HTTPS) && uri.host && !uri.userinfo && !uri.query && !uri.fragment
      end
      entry
    rescue URI::InvalidURIError
      fail_contract
    end

    class Generator < Jekyll::Generator
      safe true
      priority :highest

      def generate(site)
        manual = (site.config["unaltraweb"] || {})["manual"] || {}
        pdf = manual["pdf"] || {}
        mode = pdf.fetch("delivery", "local-build")
        ManualDownloads.fail_contract unless %w[local-build external].include?(mode)
        return unless mode == "external"

        ManualDownloads.fail_contract unless (site.config["unaltraweb"] || {})["site_profile"] == "unaltremanual" && pdf["enabled"] == true
        catalogue = site.data["manual_downloads"]
        languages = pdf["languages"] || site.config["languages"] || [site.config["default_lang"] || site.config["lang"]]
        ManualDownloads.fail_contract unless languages.is_a?(Array) && (1..24).cover?(languages.length) && languages.uniq == languages &&
                                             languages.all? { |lang| lang.is_a?(String) && /\A[A-Za-z0-9][A-Za-z0-9_-]*\z/.match?(lang) }
        ManualDownloads.fail_contract unless catalogue.is_a?(Hash) && catalogue.keys.sort == %w[kind schema_version languages].sort &&
                                             catalogue["kind"] == "unaltraweb.manual-downloads" && catalogue["schema_version"] == 1 &&
                                             catalogue["languages"].is_a?(Hash) && catalogue["languages"].keys.sort == languages.sort
        catalogue["languages"].each_value { |entry| ManualDownloads.validate_entry(entry) }
        paths = languages.map do |lang|
          path = (pdf["output"] || "assets/pdf/manual-{lang}.pdf").gsub("{lang}", lang)
          ManualDownloads.fail_contract if path.start_with?("/") || path.split("/").any? { |part| ["", ".", ".."].include?(part) } || path.include?("\\")
          path
        end
        # Ignore existing generated PDF copies without deleting or rewriting them.
        site.static_files.reject! { |file| paths.include?(file.relative_path.delete_prefix("/")) }
      end
    end
  end
end
