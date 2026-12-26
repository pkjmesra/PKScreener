# Usage Analytics (Google Analytics 4)

Developer reference for what PKScreener reports, how, and what to register in the GA4 admin.
Code: `pkscreener/classes/PKAnalytics.py` (service, events), `pkscreener/classes/AnalyticsCollectors.py`
(silent collectors), transport: `PKDevTools.classes.pubsub.subscriber` (GA4 Measurement Protocol).

## Rules of the road

* **Switch**: `enableUsageAnalytics` in `pkscreener.ini` (`y`/`n`). `n` disables every collector, hook and event below.
* **Silent**: no prompts, background threads only, every failure is swallowed. Anything the platform cannot tell is omitted.
* **GA4 limits** (the transport does not enforce them; `AnalyticsCollectors.cap_params` does): max **25 parameters per
  event**, names <= 40 chars, string values <= 100 chars. An over-limit event is rejected by GA4 as a whole.
* **Parameter names** are sanitised by the transport: every character outside `[A-Za-z0-9_]` becomes `_`
  (`geo.country` -> `geo_country`). Register the **sanitised** name.
* **Event-specific values** are sent as `dim_<name>`; numbers stay numeric (usable as custom metrics), everything else is text.
* **Profile events** (`Sys_profile_*`) carry static facts **once per session** under their plain names (no `dim_`).
* **Quotas** (standard GA4 property): 50 event-scoped custom dimensions and 50 custom metrics. The tables below are
  ordered by priority; the *Register* column says what fits. Unregistered parameters are still collected and are available
  in the BigQuery export, just not in the GA4 UI.
* Registering is a manual step in GA4: *Admin -> Data display -> Custom definitions -> Create custom dimension/metric*,
  scope **Event**, "Event parameter" = the name in the tables. Data appears only from registration onwards.
* Unverified: `user_id` is also a GA4 reserved *user property* name; if GA rejects it as an event parameter, rename it in
  `_send_event_sync`.

## Events

| Event name | Sent when | Source |
|---|---|---|
| `App_start` | service created | `PKAnalyticsService.__init__` |
| `App_launch` | right after start | `_send_launch_event` |
| `Sys_profile_machine` / `_runtime` / `_console` / `_network` / `_user` | once, after the IP lookup finished or failed | `_send_profile_events` |
| `Scan_request` | a scan is chosen | `globals.py` -> `scan_requested` |
| `Scan_first_result` | first live result of a scan (once per scan) | `globals.py` -> `scan_first_result` |
| `Scan_final_result` | final result is ready | `globals.py` -> `scan_finished` |
| `Feat_menu_choice` | a menu path is selected | `MenuNavigation` -> `track_menu_choice` |
| `Sys_console_ui` | the multi-window UI started, or why it did not (not a terminal, too small, Windows not opted in, ANSI input unavailable) | `pkscreenercli._maybe_start_tui` |
| `Sys_console_input` | first mouse `hover` / `click` / `wheel` of the session - proves the console delivers it (tooltips need hover or click) | `PKTui._note_input` |
| `Sys_window` | the user resized a UI window (only if the size changed) | `PKTui.save_layout` |
| `Sys_ping` | every 60 s | `pkscreenercli.ping_analytics` |
| `Err_<ErrorType>` | uncaught exception; any error the code logs and swallows; HTTP failure; non-zero exit code; failed decorated function | `_install_hooks`, `report_error`, `report_http_error` |
| `App_exit` | once, at exit | `send_exit` |
| `Perf_*`, `Feat_use`, decorator events (`track_event`) | as decorated in code | pre-existing |

## Parameters on every event (base)

Fixed order = priority; the last ones are dropped first if an event would exceed 25.

| Parameter | Type | Register |
|---|---|---|
| `event_category`, `event_action`, `event_label` | dimension | yes |
| `event_value` | metric (count) | yes |
| `session_duration` | metric (seconds) | yes |
| `user_id` | dimension | yes |
| `user_type`, `os`, `os_version`, `app_version`, `launcher`, `is_runner` | dimension | yes |
| `geo_country`, `geo_region`, `geo_city` | dimension | yes |
| `session_id`, `engagement_time_msec` | GA4 built-ins | no |

## Event-specific parameters (`dim_*`)

| Parameter | Type | Event(s) | Register |
|---|---|---|---|
| `dim_scan_type` | dim | Scan_request, Scan_first_result, Scan_final_result | yes |
| `dim_menu_path` | dim | Scan_request, Feat_menu_choice | yes |
| `dim_ui_mode` (`classic`/`tui`/`tui_monitor`) | dim | Scan_*, Feat_menu_choice, Sys_window, Sys_ping, Err_*, App_exit | yes |
| `dim_window` (`COLSxROWS`) | dim | App_launch, Sys_window, Sys_ping | yes |
| `dim_splash_console`, `dim_splash_native`, `dim_splash_disabled` | dim | App_launch | yes |
| `dim_launch_utc` | dim | App_launch | yes |
| `dim_launch_local` | dim | App_launch | BigQuery only |
| `dim_tui_started`, `dim_tui_reason`, `dim_vt_input`, `dim_console_host` | dim | Sys_console_ui (`dim_console_host` also on Sys_console_input) | BigQuery only (use `Sys_profile_console.console_host`) |
| `dim_input` (`hover`/`click`/`wheel`) | dim | Sys_console_input | yes |
| `dim_error_message` (scrubbed, 200 chars), `dim_context` | dim | Err_* | yes |
| `dim_error_code` (HTTP status, errno / winerror, return or exit code, `none` = no response), `dim_error_origin` (`module:function`, a feature name, `uncaught_main`/`uncaught_thread`, `sys.exit`) | dim | Err_* | yes |
| `dim_error_where` (`file.py:line:function` of the failing frame) | dim | Err_* | BigQuery only |
| `dim_exit_code` | dim | App_exit | BigQuery only |
| `dim_errors_suppressed` | metric | App_exit | yes |
| `dim_scan_no`, `dim_since_launch_s` | metric | Scan_request | yes |
| `dim_count`, `dim_first_result_s` | metric | Scan_first_result | yes |
| `dim_total_s`, `dim_results`, `dim_stocks`, `dim_stocks_per_s` (`dim_first_result_s` again) | metric | Scan_final_result | yes |
| `dim_launch_delay_s`, `dim_startup_s` | metric | App_launch | yes |
| `dim_rss_mb`, `dim_cpu_pct`, `dim_threads`, `dim_sys_cpu_pct`, `dim_sys_mem_pct` | metric | Sys_ping, App_exit (`rss_mb`, `threads`) | yes |
| `dim_open_files` | metric | Sys_ping | BigQuery only |
| `dim_usage_s`, `dim_scans`, `dim_menu_choices`, `dim_errors`, `dim_error_no` | metric | App_exit, Err_* | yes |
| `dim_win_cmd_w`, `dim_win_main_frac`, `dim_win_top_h_scan`, `dim_win_top_h_results` | metric | Sys_window | yes |
| `dim_duration`, `dim_duration_ms`, `dim_success`, `dim_error`, `dim_menu_path`, `dim_function_name`, `dim_param_*`, `dim_result_type`, `dim_user_exists`, `dim_premium`, `dim_tel_user_id` | mixed | pre-existing decorators / login | BigQuery only unless you need them |

`scan_type`, `result_count`, `duration` (without `dim_`) are the plain parameters of the legacy `User_scan_completed_*` event.

## Profile events (plain names, once per session)

Each group is one event, <= 23 parameters.

**`Sys_profile_machine`** - dimensions: `os_name`, `os_release`, `os_build`, `os_arch`, `os_platform`, `cpu_model`,
`python_version`, `python_impl`, `host_hash` (stable hash of the host name, not the name), `locale`, `tz_name`, `screen_px`
(Windows only), `on_battery`. Metrics: `cpu_logical`, `cpu_physical`, `cpu_mhz`, `ram_total_mb`, `ram_avail_mb`,
`disk_total_gb`, `disk_free_gb`, `tz_utc_offset_min`.

**`Sys_profile_runtime`** - dimensions: `exe_path`, `app_path`, `cwd`, `args` (anything containing token/secret/password/
api key is removed), `frozen`, `in_venv`, `term`, `shell`, `is_tty`, `is_ci`, `is_docker`, `pid`. Metrics: `term_cols`,
`term_rows`.

**`Sys_profile_console`** - which console runs the program and how it was installed. Dimensions: `console_host`
(`windows_terminal`, `conhost` = the classic window cmd/PowerShell open in, `vscode`, `jetbrains`, `conemu`,
`mintty_git_bash`, `iterm2`, `apple_terminal`, `vte_terminal` = GNOME Terminal & co, `konsole`, other `TERM_PROGRAM`
names), `shell_kind` (`cmd`, `powershell`, `pwsh`, `bash`, `zsh`, `fish`, `git_bash`, `wsl`), `parent_chain` (names of
the parent processes, nearest first, no arguments), `term_program`, `term_type`, `color` (`none`/`ansi`/`truecolor`),
`is_ssh`, `is_wsl`, `is_tmux`, `install_kind` (`pip`, `source`, `docker`, `onefile_binary`, `onedir_binary`),
`encoding`. Metrics (Windows only): `win_build`, `win_console_cp`.

**`Sys_profile_network`** (from ipinfo.io over HTTPS) - dimensions: `ip`, `country`, `region`, `city`, `postal`, `loc`,
`isp`, `ip_timezone`, `hostname`.

**`Sys_profile_user`** - dimensions: `os_user`, `tg_user_id` (Telegram user id of the logged-in user), `email` (never
present today: the login is a Telegram user id + OTP, the app does not know an e-mail address), `is_logged_in`, `premium`,
`domain`, `fqdn_hash`.

## What to register (fits the 50 + 50 quotas)

**Custom dimensions (49 of 50)**: `event_category`, `event_action`, `event_label`, `user_id`, `user_type`, `os`, `os_version`,
`app_version`, `launcher`, `is_runner`, `geo_country`, `geo_region`, `geo_city`, `dim_scan_type`, `dim_menu_path`,
`dim_ui_mode`, `dim_window`, `dim_splash_console`, `dim_splash_native`, `dim_splash_disabled`, `dim_launch_utc`,
`dim_error_message`, `dim_context`, `dim_error_code`, `dim_error_origin`, `country`, `region`, `city`, `isp`,
`tg_user_id`, `os_user`, `is_logged_in`, `premium`, `console_host`, `shell_kind`, `install_kind`, `dim_input`, `os_name`, `os_arch`, `cpu_model`, `python_version`, `locale`,
`tz_name`, `screen_px`, `host_hash`, `term`, `frozen`, `is_docker`.

**Custom metrics (39 of 50)**: `event_value`, `session_duration`, `dim_scan_no`, `dim_since_launch_s`, `dim_count`,
`dim_first_result_s`, `dim_total_s`, `dim_results`, `dim_stocks`, `dim_stocks_per_s`, `dim_launch_delay_s`,
`dim_startup_s`, `dim_rss_mb`, `dim_cpu_pct`, `dim_threads`, `dim_sys_cpu_pct`, `dim_sys_mem_pct`, `dim_usage_s`,
`dim_scans`, `dim_menu_choices`, `dim_errors`, `dim_errors_suppressed`, `dim_error_no`, `dim_win_cmd_w`, `dim_win_main_frac`,
`dim_win_top_h_scan`, `dim_win_top_h_results`, `cpu_logical`, `cpu_physical`, `cpu_mhz`, `ram_total_mb`, `ram_avail_mb`,
`disk_total_gb`, `disk_free_gb`, `tz_utc_offset_min`, `term_cols`, `term_rows`, `win_build`, `win_console_cp`.
Units: `*_s` seconds, `*_ms` milliseconds, `*_mb`/`*_gb` size, `*_pct` percent, `dim_win_*` columns/rows (`main_frac` is 0.15-0.85).

Everything else stays in the BigQuery export only - including `ip`, `postal`, `loc`, `ip_timezone` (they are collected;
the country/region/city dimensions cover the UI reports and the quota is full), paths, `pid`, `hostname`, `args`,
`dim_error_where`, `dim_exit_code`. That leaves 1 dimension and 11 metric slots free.

## Error capture

`PKAnalyticsService.report_error(origin, error_type, message, code, exc)` (module level: `report_error`,
`report_http_error`) is the single entry point for handled errors. It scrubs the message (home directory, account name,
tokens, e-mail addresses, URL query strings, long opaque blobs; <= 200 chars), derives the code from the exception
(`response.status_code`, `winerror`, `errno`, `returncode`, `code`) and the failing frame, and **de-duplicates**: the same
(type, origin, code) is sent 3 times per session, 50 events per session in all (the rest are counted in
`dim_errors_suppressed`). It is silent in worker processes.

Sources: uncaught exceptions (main + threads); `sys.exit(n)` with `n != 0` (and `dim_exit_code` on `App_exit`);
**every `default_logger().debug(e, exc_info=True)`, `.warning`, `.error`, `.critical`** - when logging is off (the default)
`PKDevTools`' no-op `emptylogger` is wrapped to forward them (a root-logger handler does the same for WARNING+ when
logging is on), which covers the ~880 `except` blocks without editing them; HTTP failures of the cache/data download
(`Utility.tryFetchFromServer`, `AssetsManager.downloadPkl`) and the update check; scan worker start failures;
`@track_performance` failures.

Not covered: exceptions inside scan **worker processes** (they log at debug level through `PKDevTools`, and a worker would
have to start its own analytics session), and errors printed by third-party libraries without going through logging.

## Limits and caveats

* Profile events are separate events: in the GA4 UI their dimensions cannot be combined with another event's metrics.
  Join them in BigQuery on `session_id` (set on every event).
* Personal data: IP address, `postal`, `loc`, `os_user`, `tg_user_id`, `cwd`/`app_path`/`exe_path` can identify a person.
  Name them in your privacy notice. `enableUsageAnalytics: n` is the user's opt-out.
* `Sys_ping` needs `psutil`; without it the memory/CPU values are simply absent.
* Adding a parameter to an event: put it in a collector group or a `custom_dimensions` dict, add it to the tables above;
  `test/window_layout_and_analytics_test.py::test_documented_profile_parameters` fails when a profile key is undocumented.
