-- nd.lua: coloured terminal output and controls for nd (Navidrome), matching radio.lua.
local opts = require("mp.options")
local o = { playlist = "library", artist = "", performer = "", host = "alfdroid", shuffle = "yes" }
opts.read_options(o, "nd")

local COLOURS = { "8dd3c7", "bebada", "fb8072", "80b1d3", "fdb462", "b3de69", "fccde5", "bc80bd" }

local function rgb(hex, text, bold)
  local r, g, b = tonumber(hex:sub(1, 2), 16), tonumber(hex:sub(3, 4), 16), tonumber(hex:sub(5, 6), 16)
  return string.format("\27[%s38;2;%d;%d;%dm%s\27[0m", bold and "1;" or "", r, g, b, text)
end

local function dim(text) return "\27[2m" .. text .. "\27[0m" end

local function columns()
  return (mp.get_property_number("term-size/w", 80) or 80) - 1
end

local function clip(line, room)
  local out, w, k = {}, 0, 1
  while k <= #line do
    local esc = line:match("^\27%[[%d;?]*%a", k)
    if esc then
      out[#out + 1], k = esc, k + #esc
    else
      local ch = line:match("^[%z\1-\127\194-\244][\128-\191]*", k) or line:sub(k, k)
      if w + 1 > room then break end
      out[#out + 1], w, k = ch, w + 1, k + #ch
    end
  end
  return table.concat(out) .. "\27[0m"
end

local function say(line)
  io.write("\r\27[K" .. clip(line, columns()) .. "\n")
  io.flush()
end

local function fmt_time(sec)
  if not sec or sec < 0 then return "" end
  local s = math.floor(sec + 0.5)
  return string.format("%d:%02d", math.floor(s / 60), s % 60)
end

local header_done = false
local cur_title, cur_colour, cur_lyric, next_lyric, cur_idx, cur_dots = "", COLOURS[1], "", "", 0, -1
local cur_had_dots = false
local last_next_had_dots = false
local cur_count, cur_mode = 0, "in order"
local history = {}
local show_lyrics = false
local modal = false
local info_modal = false
local menu_pos = 1
local menu_buf = ""

local function height()
  return mp.get_property_number("term-size/h", 24) or 24
end

local function format_dots(n)
  if n < 0 then return "" end
  local parts = {}
  for i = 1, 4 do
    if i <= n then
      parts[#parts + 1] = rgb("ffffb3", "·", true)
    else
      parts[#parts + 1] = dim("·")
    end
  end
  return table.concat(parts, "") .. " "
end

local function draw_all()
  if modal or info_modal then return end
  local h = height()
  local cols = columns()
  local out = { "\27[H" }

  -- Rows 1-4: fixed title/author, performer/meta, legend, rule
  local row1 = o.artist ~= "" and (rgb("bebada", o.playlist, true) .. dim(" — ") .. o.artist) or rgb("bebada", o.playlist, true)
  out[#out + 1] = clip(row1, cols) .. "\27[K\n"
  local meta = string.format("%d tracks · %s · %s", cur_count, cur_mode, o.host)
  local sub = o.performer ~= "" and (o.performer .. "  " .. dim(meta)) or dim(meta)
  out[#out + 1] = clip(sub, cols) .. "\27[K\n"
  out[#out + 1] = clip(dim("←→ seek · <> skip · 9/0 vol · t list · i info · y lyrics · [] sync · q quit"), cols) .. "\27[K\n"
  out[#out + 1] = clip(dim(string.rep("─", math.min(cols, 68))), cols) .. "\27[K\n"

  -- Rows 5 .. (h-4 when lyrics on, else h-1): scrolling track history
  local bottom_reserve = show_lyrics and 4 or 1
  local body_rows = math.max(0, h - 4 - bottom_reserve)
  local start = math.max(1, #history - body_rows + 1)
  for r = 1, body_rows do
    local line = history[start + r - 1] or ""
    out[#out + 1] = (line ~= "" and clip(line, cols) or "") .. "\27[K\n"
  end

  -- Rows h-3, h-2: fixed 2-line alternating lyrics (with blank line h-1 above status)
  if show_lyrics and h >= 7 then
    local prefix_next = "  " .. format_dots(cur_dots)
    local pad_next = cur_dots >= 0 and 7 or 2
    local prefix_cur = cur_had_dots and ("  " .. format_dots(4)) or "  "
    local pad_cur = cur_had_dots and 7 or 2
    local l1, l2
    if cur_idx < 0 then
      l1 = prefix_next .. dim(clip(cur_lyric, cols - pad_next))
      l2 = "  " .. dim(clip(next_lyric, cols - 2))
    elseif (cur_idx % 2) == 0 then
      l1 = prefix_cur .. rgb("ffffb3", clip(cur_lyric, cols - pad_cur))
      l2 = prefix_next .. dim(clip(next_lyric, cols - pad_next))
    else
      l1 = prefix_next .. dim(clip(next_lyric, cols - pad_next))
      l2 = prefix_cur .. rgb("ffffb3", clip(cur_lyric, cols - pad_cur))
    end
    out[#out + 1] = string.format("\27[%d;1H\27[2K%s\27[%d;1H\27[2K%s\27[%d;1H\27[2K", h - 3, l1, h - 2, l2, h - 1)
  end

  -- Leave cursor on row h (mpv's status line)
  out[#out + 1] = string.format("\27[%d;1H", h)
  io.write(table.concat(out))
  io.flush()
end

local function read_lead()
  local f = io.open(os.getenv("HOME") .. "/.config/nd/lyric-lead", "r")
  if not f then return 0.0 end
  local v = tonumber(f:read("*a")) or 0.0
  f:close()
  return v
end

local cur_lead = read_lead()
local last_sec = -1
local last_filled = -1
local cur_notice = ""
local notice_timer = nil
local cur_album_available = false

local function bar_width()
  local lead_txt = cur_lead ~= 0.0 and string.format("  ·  lead %+.2fs", cur_lead) or ""
  local paused = mp.get_property_bool("pause", false)
  local prefix_w = 2 + (paused and 8 or 0) + 8
  local suffix_w = 2 + 9 + 13 + #lead_txt
  local target_w = math.min(columns(), 68)
  return math.max(8, target_w - prefix_w - suffix_w - 2)
end

local function filled_count(width)
  local pos = mp.get_property_number("time-pos", 0) or 0
  local dur = mp.get_property_number("duration", 0) or 0
  if dur <= 0 then return 0 end
  return math.floor(math.max(0, math.min(1, pos / dur)) * width + 0.5)
end

local function progress_bar(width)
  local dur = mp.get_property_number("duration", 0) or 0
  if dur <= 0 then return "" end
  local filled = filled_count(width)
  local bar = "\27[0m" .. rgb("ffffff", string.rep("─", filled), false) .. dim(string.rep("─", width - filled))
  return "  " .. bar
end

local function set_status()
  if cur_notice ~= "" and not info_modal then
    mp.set_property("term-status-msg", rgb("ffffb3", "♪ " .. clip(cur_notice, math.max(10, columns() - 4))))
    return
  end
  if mp.get_property_bool("idle-active", false) then
    mp.set_property("term-status-msg", "\27[2m♪ finished  ·  vol ${volume}%\27[0m")
    return
  end
  local lead_txt = cur_lead ~= 0.0 and string.format("  ·  lead %+.2fs", cur_lead) or ""
  local w = bar_width()
  last_filled = filled_count(w)
  local bar = progress_bar(w)
  mp.set_property("term-status-msg",
    "\27[2m♪ ${?pause==yes:\27[38;2;253;180;98mpaused\27[0m  \27[2m}${time-pos}" .. bar .. "\27[2m  -${time-remaining}  ·  vol ${volume}%" .. lead_txt .. "\27[0m")
end

mp.observe_property("idle-active", "bool", function(_, val)
  if val and header_done and not modal and not info_modal then
    draw_all()
  end
  set_status()
end)

mp.register_event("idle", function()
  if header_done and not modal and not info_modal then
    draw_all()
    set_status()
  end
end)

mp.register_script_message("nd-notice", function(msg)
  cur_notice = msg or ""
  if notice_timer then notice_timer:kill() end
  notice_timer = mp.add_timeout(5, function()
    cur_notice = ""
    if info_modal then draw_info() end
    set_status()
  end)
  if info_modal then draw_info() end
  set_status()
end)

mp.register_script_message("nd-album-state", function(st)
  cur_album_available = (st == "available")
  if info_modal then draw_info() end
end)

mp.add_key_binding("g", "grab-album", function()
  if cur_album_available then return end
  mp.set_property("user-data/nd-grab", tostring(mp.get_time()))
end)

mp.observe_property("time-pos", "number", function(_, val)
  local sec = val and math.floor(val) or -1
  local filled = filled_count(bar_width())
  if sec ~= last_sec or filled ~= last_filled then
    last_sec = sec
    set_status()
  end
end)

mp.register_script_message("nd-lyric", function(cur, nxt, idx, dots)
  local new_idx = tonumber(idx) or 0
  local new_dots = tonumber(dots) or -1
  if (cur or "") == "" and (nxt or "") == "" then
    cur_had_dots = false
    last_next_had_dots = false
  elseif new_idx ~= cur_idx then
    cur_had_dots = last_next_had_dots
    last_next_had_dots = false
  end
  if new_dots >= 0 then
    last_next_had_dots = true
  end
  cur_lyric = cur or ""
  next_lyric = nxt or ""
  cur_idx = new_idx
  cur_dots = new_dots
  if show_lyrics and not modal then
    draw_all()
  end
end)

local function nudge_lead(delta)
  local path = os.getenv("HOME") .. "/.config/nd/lyric-lead"
  cur_lead = math.floor((read_lead() + delta) * 20 + 0.5) / 20
  local w = io.open(path, "w")
  if w then
    w:write(string.format("%.2f\n", cur_lead))
    w:close()
  end
  set_status()
end

mp.add_key_binding("[", "lyric-earlier", function() nudge_lead(-0.05) end)
mp.add_key_binding("]", "lyric-later", function() nudge_lead(0.05) end)

mp.add_key_binding("y", "toggle-lyrics", function()
  show_lyrics = not show_lyrics
  draw_all()
end)

local draw_menu

local function digit_keys(enable)
  for d = 0, 9 do
    local name = "menu-digit-" .. d
    if enable then
      mp.add_forced_key_binding(tostring(d), name, function()
        if not modal then return end
        local n = mp.get_property_number("playlist-count", 1)
        menu_buf = menu_buf .. tostring(d)
        local target = tonumber(menu_buf)
        if not target or target < 1 or target > n then
          menu_buf = tostring(d)
          target = tonumber(menu_buf)
        end
        if target and target >= 1 and target <= n then
          menu_pos = target
        end
        draw_menu()
      end)
    elseif d >= 1 and d <= 8 then
      mp.add_forced_key_binding(tostring(d), name, function() end)
    else
      mp.remove_key_binding(name)
    end
  end
end

digit_keys(false)
mp.add_forced_key_binding("m", "noop-mute", function() end)
local function step_volume(delta)
  local v = math.max(0, math.min(130, (mp.get_property_number("volume", 100) or 100) + delta))
  mp.set_property_number("volume", v)
  set_status()
end
mp.add_forced_key_binding("9", "vol-down", function() step_volume(-5) end, { repeatable = true })
mp.add_forced_key_binding("0", "vol-up", function() step_volume(5) end, { repeatable = true })

local function modal_off()
  if not modal and not info_modal then return end
  modal = false
  info_modal = false
  menu_buf = ""
  digit_keys(false)
  mp.add_forced_key_binding("m", "noop-mute", function() end)
  mp.add_forced_key_binding("9", "vol-down", function() step_volume(-5) end, { repeatable = true })
  mp.add_forced_key_binding("0", "vol-up", function() step_volume(5) end, { repeatable = true })
  io.write("\27[2J\27[H")
  io.flush()
  draw_all()
  set_status()
end

local function draw_info()
  if not info_modal then return end
  local cols = columns()
  local function tag(k)
    return mp.get_property("metadata/by-key/" .. k)
           or mp.get_property("metadata/by-key/" .. k:upper())
           or mp.get_property("metadata/by-key/" .. k:lower())
           or ""
  end
  local sr = mp.get_property_number("audio-params/samplerate")
  local br = mp.get_property_number("audio-bitrate")
  local rows = {
    { "Title", tag("title") ~= "" and tag("title") or mp.get_property("media-title", "?") },
    { "Artist", tag("artist") },
    { "Album Artist", tag("album_artist") ~= "" and tag("album_artist") or o.artist },
    { "Album", tag("album") ~= "" and (tag("album") .. (cur_album_available and " (album available)" or "")) or "" },
    { "Year", tag("date") ~= "" and tag("date") or tag("year") },
    { "Track", tag("track") },
    { "Genre", tag("genre") },
    { "Composer", tag("composer") },
    { "Duration", fmt_time(mp.get_property_number("duration")) },
    { "Codec", mp.get_property("audio-codec-name", "") },
    { "Rate", sr and (tostring(sr) .. " Hz") or "" },
    { "Bitrate", br and (string.format("%d kbps", math.floor(br / 1000))) or "" },
    { "Source", o.playlist .. " (" .. o.host .. ")" },
  }
  local out = { "\27[H\27[2J" }
  out[#out + 1] = clip(rgb("bebada", "Track info", true), cols) .. "\27[K\n"
  out[#out + 1] = clip(dim(string.rep("─", math.min(cols, 68))), cols) .. "\27[K\n"
  local idx = 0
  for _, r in ipairs(rows) do
    if r[2] and r[2] ~= "" then
      idx = idx + 1
      local col = COLOURS[(idx - 1) % #COLOURS + 1]
      out[#out + 1] = clip(dim(string.format("%-14s", r[1])) .. rgb(col, r[2], idx == 1), cols) .. "\27[K\n"
    end
  end
  local hint = cur_album_available and "i or Esc close" or "g get album · i or Esc close"
  local notice_line = cur_notice ~= "" and ("\27[K\n" .. clip(rgb("ffffb3", cur_notice), cols)) or ""
  out[#out + 1] = "\27[K\n" .. clip(dim(hint), cols) .. notice_line .. "\27[K\n\27[J" .. string.format("\27[%d;1H", height())
  io.write(table.concat(out))
  io.flush()
end

local function toggle_info()
  if info_modal then
    modal_off()
    return
  end
  if modal then
    modal_off()
  end
  info_modal = true
  set_status()
  draw_info()
end

draw_menu = function()
  if not modal then return end
  local n = mp.get_property_number("playlist-count", 0)
  local playing = mp.get_property_number("playlist-pos-1", 1)
  local cols = columns()
  local rows = (mp.get_property_number("term-size/h", 24) or 24) - 2
  local start = math.max(1, math.min(menu_pos - math.floor(rows / 2), n - rows + 1))
  local stop = math.min(n, start + rows - 1)
  local out = { "\27[H" }
  for i = start, stop do
    local name = mp.get_property("playlist/" .. (i - 1) .. "/title") or "?"
    if o.performer ~= "" then
      name = name:gsub("^" .. o.performer:gsub("(%W)", "%%%1") .. "%s*%-%s*", "")
    end
    if o.artist ~= "" then
      name = name:gsub("^" .. o.artist:gsub("(%W)", "%%%1") .. "%s*%-%s*", "")
    end
    local mark = (i == menu_pos and rgb("b3de69", "►") or (i == playing and rgb("fdb462", "♪") or " "))
    local num = string.format("%2d", i)
    local line = mark .. " " .. rgb(COLOURS[(i - 1) % #COLOURS + 1], num .. "  " .. name)
    out[#out + 1] = clip(line, cols) .. "\27[K\n"
  end
  local hint = menu_buf ~= "" and ("jump " .. menu_buf .. " · Enter play · t or Esc close")
               or "↑/↓ j/k or # jump · Enter play · t or Esc close"
  out[#out + 1] = clip(dim(hint), cols) .. "\27[K\n\27[J" .. string.format("\27[%d;1H", height())
  io.write(table.concat(out))
  io.flush()
end

local function toggle_menu()
  if modal then
    modal_off()
    return
  end
  local n = mp.get_property_number("playlist-count", 0)
  if n == 0 then return end
  modal = true
  menu_buf = ""
  menu_pos = math.max(1, mp.get_property_number("playlist-pos-1", 1) or 1)
  digit_keys(true)
  set_status()
  io.write("\27[?1049h\27[2J")
  draw_menu()
end

local function move_menu(delta)
  if not modal then return end
  menu_buf = ""
  local n = mp.get_property_number("playlist-count", 1)
  menu_pos = ((menu_pos - 1 + delta) % n) + 1
  draw_menu()
end

local function play_selected()
  if not modal then return end
  local target = menu_pos - 1
  modal_off()
  mp.set_property("playlist-pos", target)
end

mp.add_key_binding("t", "tracks", toggle_menu)
mp.add_key_binding("i", "track-info", toggle_info)
mp.add_key_binding("ESC", "close-menu", modal_off)
mp.add_key_binding("j", "menu-down", function() move_menu(1) end)
mp.add_key_binding("k", "menu-up", function() move_menu(-1) end)
mp.add_key_binding("DOWN", "menu-down-arrow", function() move_menu(1) end)
mp.add_key_binding("UP", "menu-up-arrow", function() move_menu(-1) end)
mp.add_key_binding("ENTER", "menu-play", play_selected)

mp.add_key_binding("<", "track-prev", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  local pos = mp.get_property_number("playlist-pos", -1)
  mp.set_property("playlist-pos", pos < 0 and (n - 1) or ((pos - 1) % n))
end)
mp.add_key_binding(">", "track-next", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  mp.set_property("playlist-pos", (mp.get_property_number("playlist-pos", 0) + 1) % n)
end)

mp.register_event("file-loaded", function()
  local pos = mp.get_property_number("playlist-pos-1", 1) or 1
  local count = mp.get_property_number("playlist-count", 1) or 1
  local artist = mp.get_property("metadata/by-key/artist") or mp.get_property("metadata/by-key/ARTIST") or ""
  local title = mp.get_property("metadata/by-key/title") or mp.get_property("metadata/by-key/TITLE") or ""
  local pl_title = mp.get_property("playlist/" .. (pos - 1) .. "/title") or ""
  local display
  if (o.artist ~= "" or o.performer ~= "") and title ~= "" then
    display = title
    if o.performer ~= "" then
      display = display:gsub("^" .. o.performer:gsub("(%W)", "%%%1") .. "%s*%-%s*", "")
    end
    if o.artist ~= "" then
      display = display:gsub("^" .. o.artist:gsub("(%W)", "%%%1") .. "%s*%-%s*", "")
    end
  elseif artist ~= "" and title ~= "" then
    display = artist .. " - " .. title
  else
    display = (pl_title ~= "" and pl_title) or mp.get_property("media-title", "")
  end
  local album = mp.get_property("metadata/by-key/album") or mp.get_property("metadata/by-key/ALBUM") or ""
  local dur = fmt_time(mp.get_property_number("duration"))
  local col = COLOURS[(pos - 1) % #COLOURS + 1]
  cur_title, cur_colour = display, col

  cur_count = count
  cur_mode = o.shuffle == "yes" and "shuffle" or "in order"
  local tail_parts = {}
  if album ~= "" and not o.playlist:lower():find(album:lower(), 1, true) then
    tail_parts[#tail_parts + 1] = album
  end
  if dur ~= "" then tail_parts[#tail_parts + 1] = dur end
  local tail = #tail_parts > 0 and ("  " .. dim(table.concat(tail_parts, " · "))) or ""
  history[#history + 1] = dim(string.format("%2d/%d", pos, count) .. "  ") .. rgb(col, display) .. tail

  if not header_done then
    header_done = true
    io.write("\27[?1049h\27[2J\27[H")
    io.flush()
  end

  if modal then
    draw_menu()
  else
    draw_all()
  end
  set_status()
end)

local last_w, last_h = columns(), height()

local function on_resize()
  last_w, last_h = columns(), height()
  if cur_title ~= "" then set_status() end
  if modal then
    io.write("\27[2J\27[H")
    io.flush()
    draw_menu()
  elseif info_modal then
    draw_info()
  elseif header_done then
    io.write("\27[2J\27[H")
    io.flush()
    draw_all()
  end
end

mp.observe_property("term-size/w", "number", on_resize)
mp.observe_property("term-size/h", "number", on_resize)
mp.add_periodic_timer(0.25, function()
  if columns() ~= last_w or height() ~= last_h then
    on_resize()
  end
end)

mp.register_event("start-file", function()
  if header_done and not modal then
    draw_all()
  end
end)

mp.register_event("shutdown", function()
  modal_off()
  io.write("\27[?1049l")
  io.flush()
end)
