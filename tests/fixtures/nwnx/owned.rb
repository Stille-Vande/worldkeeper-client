STDOUT.sync = true
raise 'Ruby initialization incomplete' unless Time.now.year >= 2026
require 'json'
raise 'Ruby standard library unavailable' unless JSON.parse('{"ok":true}')['ok']
puts 'WORLDKEEPER_RUBY_FIXTURE_OK'
