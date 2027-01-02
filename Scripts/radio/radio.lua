-- Radio: replaces mpv's startup messages with coloured lines of my own.
-- Each station gets a header with its name and stream details (format, bitrate, sample rate,
-- channels, audio output), and each new piece gets a line with the time it started,
-- so the pane keeps a history of what played. Each station's name and current piece are in its own colour; details and times are dim.
local function rgb(hex, text, bold)
  local r, g, b = tonumber(hex:sub(1, 2), 16), tonumber(hex:sub(3, 4), 16), tonumber(hex:sub(5, 6), 16)
  return string.format("\27[%s38;2;%d;%d;%dm%s\27[0m", bold and "1;" or "", r, g, b, text)
end

local function dim(text) return "\27[2m" .. text .. "\27[0m" end

-- Every line is cut to the pane's width so none wraps; mpv reports the width in
-- term-size. A character's width counts terminal cells: CJK, Hangul, full-width forms
-- and emoji take two, everything else one.
local function cells(cp)
  if (cp >= 0x1100 and cp <= 0x115F) or (cp >= 0x2E80 and cp <= 0xA4CF) or (cp >= 0xAC00 and cp <= 0xD7A3)
     or (cp >= 0xF900 and cp <= 0xFAFF) or (cp >= 0xFE30 and cp <= 0xFE4F) or (cp >= 0xFF00 and cp <= 0xFF60)
     or (cp >= 0xFFE0 and cp <= 0xFFE6) or (cp >= 0x1F300 and cp <= 0x1FAFF) or (cp >= 0x20000 and cp <= 0x3FFFD) then
    return 2
  end
  return 1
end

local function codepoint(ch)
  local b, n = ch:byte(1), #ch
  if n == 1 then return b end
  local cp = b % (2 ^ (7 - n))
  for k = 2, n do cp = cp * 64 + ch:byte(k) % 64 end
  return cp
end

local UTF8_CHAR = "[%z\1-\127\194-\244][\128-\191]*"

local function width(text)
  local w = 0
  for ch in text:gmatch(UTF8_CHAR) do w = w + cells(codepoint(ch)) end
  return w
end

-- Plain text cut to at most room cells, ending in … when something was cut.
local function fit(text, room)
  if room <= 0 then return "" end
  if width(text) <= room then return text end
  local out, w = {}, 0
  for ch in text:gmatch(UTF8_CHAR) do
    local c = cells(codepoint(ch))
    if w + c > room - 1 then break end
    out[#out + 1], w = ch, w + c
  end
  return table.concat(out) .. "…"
end

-- The usable width: the pane's columns minus the last one, so a line of exactly the
-- pane's width cannot wrap either.
local function columns()
  return (mp.get_property_number("term-size/w", 80) or 80) - 1
end

-- A line wider than the pane ends at its edge instead of wrapping onto the next row:
-- colour codes pass through uncounted, and the line's colour is reset where it ends.
-- The terminal's own wrapping stays on, because mpv redraws its status line by counting
-- the rows it wrapped into.
local function clip(line, room)
  local plain = line:gsub("\27%[[%d;?]*%a", "")
  if width(plain) <= room then return line end
  local out, w, k = {}, 0, 1
  while k <= #line do
    local esc = line:match("^\27%[[%d;?]*%a", k)
    if esc then
      out[#out + 1], k = esc, k + #esc
    else
      local ch = line:match("^" .. UTF8_CHAR, k) or line:sub(k, k)
      local c = cells(codepoint(ch))
      if w + c > room then break end
      out[#out + 1], w, k = ch, w + c, k + #ch
    end
  end
  return table.concat(out) .. "\27[0m"
end

local function say(line)
  io.write("\r\27[K" .. clip(line, columns()) .. "\n")  -- clear the status line, print, let mpv redraw it
  io.flush()
end

-- The station's name in pane serve's lettering: each letter is 3 pixels wide and 4 tall,
-- drawn with half blocks, so a name takes three text rows.
-- The set covers every letter and digit a station name can carry: letters b, h, j, k, y
-- and z were missing, and digits were dropped by the filter below, so Jazz24 came out as
-- JAZZ. Shapes are mine, drawn to match the set.
local GLYPHS = {
  a = {".##", "#.#", "###", "#.#"}, b = {"##.", "#.#", "##.", "##."}, c = {"###", "#..", "#..", "###"},
  d = {"##.", "#.#", "#.#", "##."}, e = {"###", "#..", "##.", "###"}, f = {"###", "#..", "##.", "#.."},
  g = {"###", "#..", "#.#", "###"}, h = {"#.#", "#.#", "###", "#.#"}, i = {"###", ".#.", ".#.", "###"},
  j = {"..#", "..#", "#.#", "###"}, k = {"#.#", "#.#", "##.", "#.#"}, l = {"#..", "#..", "#..", "###"},
  m = {"###", "###", "#.#", "#.#"}, n = {"###", "#.#", "#.#", "#.#"}, o = {"###", "#.#", "#.#", "###"}, p = {"###", "#.#", "###", "#.."},
  q = {"###", "#.#", "###", "..#"}, r = {"###", "#.#", "##.", "#.#"}, s = {"###", "#..", "..#", "###"},
  t = {"###", ".#.", ".#.", ".#."}, u = {"#.#", "#.#", "#.#", "###"}, v = {"#.#", "#.#", "#.#", ".#."},
  w = {"#.#", "#.#", "###", "###"}, x = {"#.#", ".#.", ".#.", "#.#"}, y = {"#.#", "#.#", ".#.", ".#."},
  z = {"###", "..#", ".#.", "###"}, [" "] = {"...", "...", "...", "..."},
  ["0"] = {"###", "#.#", "#.#", "###"}, ["1"] = {".#.", "##.", ".#.", "###"}, ["2"] = {"##.", "..#", ".#.", "###"},
  ["3"] = {"###", "..#", "..#", "###"}, ["4"] = {"#.#", "#.#", "###", "..#"}, ["5"] = {"###", "#..", "..#", "###"},
  ["6"] = {"###", "#..", "###", "#.#"}, ["7"] = {"###", "..#", ".#.", ".#."}, ["8"] = {"###", "#.#", "###", "#.#"},
  ["9"] = {"###", "#.#", "###", "..#"},
}
local HALF = { ["##"] = "█", ["#."] = "▀", [".#"] = "▄", [".."] = " " }

-- S and Z, and 0 and O, come out alike at three cells wide, and 2 is close enough to Z
-- that a name would read JAZZZ4: a space goes in wherever letters meet digits, so
-- Jazz24 draws as JAZZ 24.
local function blocky(word)
  word = word:lower():gsub("[^%a%d ]", "")
  word = word:gsub("(%a)(%d)", "%1 %2"):gsub("(%d)(%a)", "%1 %2")
  local rows = { string.rep(".", 4 * #word - 1) }
  for r = 1, 4 do
    local parts = {}
    for c in word:gmatch(".") do table.insert(parts, (GLYPHS[c] or GLYPHS[" "])[r]) end
    table.insert(rows, table.concat(parts, "."))
  end
  table.insert(rows, rows[1])
  local out = {}
  for i = 1, 5, 2 do
    local line = {}
    for k = 1, #rows[i] do table.insert(line, HALF[rows[i]:sub(k, k) .. rows[i + 1]:sub(k, k)]) end
    table.insert(out, table.concat(line))
  end
  return out
end

-- Each station has its own colour, ColorBrewer Set3 in order without the yellow and the grey,
-- used for its banner and for the piece on the status line.
local COLOURS = { "8dd3c7", "bebada", "fb8072", "80b1d3", "fdb462", "b3de69", "fccde5", "bc80bd", "ccebc5",
                  "ffffb3", "d9d9d9" }

local shown, colour = "", COLOURS[1]   -- the last real piece, and the current station's colour

-- The status line ends its piece early so the tail mpv fills in still fits:
-- "  paused  " plus "00:12:59  ·  vol 100%" is 31 cells at most, and "♪ " two more.
local function status()
  local piece = clip(shown, columns() - 33)
  local r, g, b = tonumber(colour:sub(1, 2), 16), tonumber(colour:sub(3, 4), 16), tonumber(colour:sub(5, 6), 16)
  mp.set_property("term-status-msg", string.format(
    "\27[38;2;%d;%d;%dm♪ %s\27[0m  ${?pause==yes:\27[38;2;253;180;98mpaused\27[0m  }\27[2m${time-pos}  ·  vol ${volume}%%\27[0m",
    r, g, b, piece))   -- a paused station says so; otherwise it looks like a dead one at 00:00:00
end

local pending = nil
local started = false   -- the header waits until the bitrate is known
local titles = {}     -- pieces announced before the header, printed after it


mp.register_event("file-loaded", function()
  local pos = mp.get_property_number("playlist-pos-1", 1)
  local count = mp.get_property_number("playlist-count", 1)
  local name = mp.get_property("playlist/" .. (pos - 1) .. "/title") or mp.get_property("media-title", "")
  pending = { name = name, pos = pos .. "/" .. count, colour = COLOURS[(pos - 1) % #COLOURS + 1] }
  colour, shown = pending.colour, pending.name
  status()
end)

local function piece(title)
  say(dim(os.date("%H:%M")) .. "  ♪ " .. title)
end

mp.observe_property("audio-bitrate", "number", function(_, bps)
  if not (pending and bps and bps > 0) then return end
  local rate = mp.get_property_number("audio-params/samplerate", 0) / 1000
  local ch = mp.get_property_number("audio-params/channel-count", 0)
  local details = table.concat({
    pending.pos,
    mp.get_property("audio-codec-name", "?"),
    math.floor(bps / 1000 + 0.5) .. " kbps",
    string.format("%g kHz", rate),
    ch == 2 and "stereo" or (ch == 1 and "mono" or ch .. " ch"),
    mp.get_property("current-ao", "?"),
  }, "  ·  ")
  if started then
    io.write("\27[1A\r\27[K")  -- remove the status line mpv leaves behind at a switch
  else
    local keys = { { "<  >", "station" }, { "1-8 a-z", "jump" }, { "9  0", "volume" }, { "c", "channels" },
                   { "space", "pause" }, { "l", "like" }, { "q", "quit" } }
    local row, used = "", 0
    for _, k in ipairs(keys) do   -- as many keys per row as fit, then a new row
      local w = width(k[1]) + 2 + width(k[2])
      if used > 0 and used + 7 + w > columns() then say(row); row, used = "", 0 end
      if used > 0 then row, used = row .. dim("   ·   "), used + 7 end
      row, used = row .. k[1] .. dim("  " .. k[2]), used + w
    end
    say(row)
    started = true
  end
  for _, line in ipairs(blocky(pending.name)) do say(rgb(pending.colour, line)) end
  say(dim(details))
  pending = nil
  for _, t in ipairs(titles) do piece(t) end
  titles = {}
end)

-- A piece goes into the log once it has played for 30 s on the same station, so skipping
-- through stations logs nothing. The log is a tab-separated file in the XDG data folder.
local LOG = (os.getenv("XDG_DATA_HOME") or (os.getenv("HOME") .. "/.local/share")) .. "/radio/log.tsv"
local timer = nil
local watching = nil   -- {station, title} on the 30 s watch, and the piece printed last
local logged = nil     -- {station, title} of the last row, so a piece is written once

local function log(station, title)
  os.execute("mkdir -p '" .. LOG:match("(.*)/") .. "'")
  local new = io.open(LOG, "r") == nil
  local f = io.open(LOG, "a")
  if not f then return end
  if new then f:write("date\ttime\tstation\tpiece\n") end
  f:write(os.date("%Y-%m-%d\t%H:%M") .. "\t" .. station .. "\t" .. title .. "\n")
  f:close()
end

local function on_air()
  local pos = mp.get_property_number("playlist-pos", 0)
  return mp.get_property("playlist/" .. pos .. "/title") or ""
end

local function listen(station, title)
  if timer then timer:kill() end
  watching = { station = station, title = title }
  timer = mp.add_timeout(30, function()
    if logged and logged.station == station and logged.title == title then return end
    logged = watching
    log(station, title)
  end)
end

-- The rules that decide what a piece is live in radio_core.py, shared with the droid's
-- server so both boxes agree: it undoes the double encoding Venice sends, drops the
-- {+info: site} advertisement, and calls a station's own announcement a banner. One
-- short-lived python3 per title and per menu refresh, against a title every few minutes.
local function core_path()
  local p = os.getenv("RADIO_CORE")
  if p and p ~= "" then return p end
  return mp.find_config_file("radio_core.py") or (os.getenv("HOME") .. "/.settings/Scripts/radio/radio_core.py")
end

local CORE, warned = core_path(), false
local utils = mp.utils or require "mp.utils"   -- mpv 0.42 keeps these functions in the module only

local function ask_core(args, stdin)
  local cmd = { "python3", CORE }
  for _, a in ipairs(args) do cmd[#cmd + 1] = a end
  local r = utils.subprocess({
    args = cmd, stdin_data = stdin or "", capture_stdout = true,
    playback_only = false,
  })
  local answer = r and r.status == 0 and utils.parse_json(r.stdout or "")
  if not answer and not warned then
    warned = true
    say(dim("radio_core.py unreachable: showing titles as they come"))
  end
  return answer
end

-- Rai sends no StreamTitle, so its piece is only known by the droid, which reads it from
-- Rai's own current-song service. Only the droid talks to Rai: the Mac asks the droid's
-- /api/status for Rai's title instead of sniffing Rai's silent stream, the same host the
-- radio command reaches ($RADIO_HOST, default alfdroid).
local HOST = os.getenv("RADIO_HOST") or "alfdroid"

local function is_rai(name)
  return (name or ""):lower():find("rai") ~= nil
end

local function droid_args(station)
  return { "python3", "-c",
    "import json,sys,urllib.request;" ..
    "d=json.load(urllib.request.urlopen(sys.argv[1],timeout=4));" ..
    "s=next((s for s in d['stations'] if s['name']==sys.argv[2]),None);" ..
    "print(json.dumps({'title':(s or {}).get('title','')}))",
    "http://" .. HOST .. ":8080/api/status", station }
end

local function ask_droid(station)
  local r = utils.subprocess({ args = droid_args(station), capture_stdout = true, playback_only = false })
  local answer = r and r.status == 0 and utils.parse_json(r.stdout or "")
  return answer and answer.title
end

-- l: like the piece playing now, the page's rule: the announced piece at the playhead,
-- not the raw stream title. The droid owns the slugs and liked.json, so one python3
-- looks up the on-air name's slug in /api/status, then toggles the piece in /api/like.
-- quote(safe='') encodes like the page's encodeURIComponent, so both paths name one entry.
-- capture_stderr keeps python's traceback (an HTTPError from a droid too old for
-- /api/like) out of the pane. Every failed ask answers nil: a dead droid, an HTTP
-- error, a non-zero exit or unparsable output; true or false only when it answered.
local function ask_like(station, title)
  local r = utils.subprocess({
    args = { "python3", "-c",
      "import json,sys,urllib.request,urllib.parse;" ..
      "d=json.load(urllib.request.urlopen(sys.argv[1]+'/api/status',timeout=4));" ..
      "s=next((s for s in d['stations'] if s['name']==sys.argv[2]),None);s or sys.exit(2);" ..
      "q='slug='+urllib.parse.quote(s['slug'],safe='')+'&piece='+urllib.parse.quote(sys.argv[3],safe='');" ..
      "r=json.load(urllib.request.urlopen(sys.argv[1]+'/api/like?'+q,timeout=4));" ..
      "print(json.dumps({'liked':bool(r.get('liked'))}))",
      "http://" .. HOST .. ":8080", station, title },
    capture_stdout = true, capture_stderr = true, playback_only = false,
  })
  if not r or r.status ~= 0 then return nil end
  local answer = utils.parse_json(r.stdout or "")
  if type(answer) ~= "table" then return nil end
  return answer.liked and true or false
end

-- One path for a title from any source: clean it, drop the station's own announcements,
-- and ignore the announcement mpv repeats after a banner. Without python3 the stream is
-- unaffected, so the raw title stays on screen rather than nothing.
local function new_title(raw)
  if not raw or raw == "" then return end
  local station = on_air()
  local answer = ask_core({ "clean", station }, raw)
  local title, is_banner = raw, false
  if answer then title, is_banner = answer.title or "", answer.banner and true or false end
  if is_banner or title == "" then return end
  if watching and watching.station == station and watching.title == title then return end
  listen(station, title)
  shown = title
  status()
  if pending then table.insert(titles, title) else piece(title) end
end

-- c: channels menu. It draws every station's code and name at once, then asks each
-- stream for its piece in its own background process: the core reads the stream's icy
-- StreamTitle, and Rai's piece comes from the droid. Each title fills its row as it
-- lands, and after DEADLINE seconds the rows still waiting show — and their processes
-- stop, so a dead or slow server never holds the menu. It previews without switching;
-- a code or <  > then moves to the station you picked.
local DEADLINE = 2

-- Stations are picked by code: 1-8 for the first eight, then letters (skipping
-- keys this script or mpv needs). Beyond that stations are <  > only. The menu
-- prints each station's code, so a longer list stays fully reachable.
local LETTERS = { "a", "b", "d", "f", "g", "h", "j", "k", "m", "n", "t", "u", "v", "x", "y", "z" }

local function code_for(i)
  if i <= 8 then return tostring(i) end
  return LETTERS[i - 8]
end

-- The channels menu is a modal: it opens on the terminal's alternate screen, the
-- same mechanism vim uses, so the log stays untouched behind it and comes back
-- unchanged when a key closes the menu. Keys act through mpv's bindings: a code
-- jumps, c or Esc just leaves. menu holds the open menu's rows, its background
-- processes and its deadline timer.
local modal, menu = false, nil
local menu_buf = ""

local function close_menu()
  if not menu then return end
  for _, call in pairs(menu.calls) do mp.abort_async_command(call) end
  if menu.timer then menu.timer:kill() end
  menu = nil
end

local draw

local function digit_keys(enable)
  for d = 0, 9 do
    local name = "menu-digit-" .. d
    if enable then
      mp.add_forced_key_binding(tostring(d), name, function()
        if not modal or not menu then return end
        local n = #menu.names
        menu_buf = menu_buf .. tostring(d)
        local target = tonumber(menu_buf)
        if not target or target < 1 or target > n then
          menu_buf = tostring(d)
          target = tonumber(menu_buf)
        end
        if target and target >= 1 and target <= n then
          menu.pos = target
        end
        draw()
      end)
    else
      mp.remove_key_binding(name)
    end
  end
end

local function modal_off()
  if not modal then return end
  modal = false
  menu_buf = ""
  digit_keys(false)
  close_menu()
  io.write("\27[?1049l")
  io.flush()
end

local function move_menu(delta)
  if not modal or not menu then return end
  menu_buf = ""
  local n = #menu.names
  menu.pos = ((menu.pos - 1 + delta) % n) + 1
  draw()
end

local function play_selected()
  if not modal or not menu then return end
  local target = menu.pos - 1
  modal_off()
  mp.set_property("playlist-pos", target)
end

-- Redraws the whole menu from the top of the alternate screen.
draw = function()
  if not modal or not menu then return end
  local cols = columns()
  local out = { "\27[H" }
  for i, name in ipairs(menu.names) do
    local num = string.format("%2d", i)
    local head = (i == menu.pos and "►" or " ") .. " " .. num .. "  "
    local room = cols - width(head)
    local shown_name = fit(name, room)
    local title, plain = menu.titles[i], ""
    room = room - width(shown_name) - 3
    if title == nil then plain = "…"
    elseif title == "" then plain = "—"
    else plain = fit(title, room) end
    if room < width(plain) then plain = "" end
    local line = (i == menu.pos and rgb("b3de69", "►") or " ") .. " " ..
                 rgb(COLOURS[(i - 1) % #COLOURS + 1], num .. "  " .. shown_name)
    if plain ~= "" then
      line = line .. dim("   ") .. ((title == nil or title == "") and dim(plain) or plain)
    end
    out[#out + 1] = line .. "\27[K\n"
  end
  local hint = menu_buf ~= "" and ("jump " .. menu_buf .. " · Enter play · c or Esc close")
               or "↑/↓ j/k or # jump · Enter play · c or Esc close"
  out[#out + 1] = dim(fit(hint, cols)) .. "\27[K\n\27[J"
  io.write(table.concat(out))
  io.flush()
end

local function channels()
  local n = mp.get_property_number("playlist-count", 0)
  if n == 0 then return end
  modal = true
  menu_buf = ""
  local this = { names = {}, titles = {}, calls = {}, pos = mp.get_property_number("playlist-pos-1", 1) }
  menu = this
  for i = 1, n do this.names[i] = mp.get_property("playlist/" .. (i - 1) .. "/title") or "?" end
  digit_keys(true)
  io.write("\27[?1049h\27[2J")
  draw()
  for i, name in ipairs(this.names) do
    local url = mp.get_property("playlist/" .. (i - 1) .. "/filename", "")
    local args = is_rai(name) and droid_args(name) or { "python3", CORE, "sniff", name, url }
    this.calls[i] = mp.command_native_async({
      name = "subprocess", args = args, capture_stdout = true, capture_stderr = true, playback_only = false,
    }, function(_, r)
      this.calls[i] = nil
      if menu ~= this or this.titles[i] ~= nil then return end
      local answer = r and r.status == 0 and utils.parse_json(r.stdout or "")
      local title = ""
      if answer and answer.titles then
        local row = answer.titles[1]
        title = row and row.title or ""
      elseif answer then
        title = answer.title or ""
      end
      this.titles[i] = title
      draw()
    end)
  end
  this.timer = mp.add_timeout(DEADLINE, function()
    if menu ~= this then return end
    for k = 1, n do if this.titles[k] == nil then this.titles[k] = "" end end
    for _, call in pairs(this.calls) do mp.abort_async_command(call) end
    this.calls = {}
    draw()
  end)
end

mp.add_key_binding("c", "channels", function()
  if modal then modal_off() else channels() end
end)
mp.add_key_binding("ESC", "close-menu", modal_off)
mp.add_key_binding("j", "menu-down", function() move_menu(1) end)
mp.add_key_binding("k", "menu-up", function() move_menu(-1) end)
mp.add_key_binding("DOWN", "menu-down-arrow", function() move_menu(1) end)
mp.add_key_binding("UP", "menu-up-arrow", function() move_menu(-1) end)
mp.add_key_binding("ENTER", "menu-play", play_selected)

-- <  > keep mpv's wrapping playlist behaviour but also close the menu. The keys'
-- live-stream uses (seek) are pointless, so taking them over costs nothing.
mp.add_key_binding("<", "station-prev", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  mp.set_property("playlist-pos", (mp.get_property_number("playlist-pos", 0) - 1) % n)
end)
mp.add_key_binding(">", "station-next", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  mp.set_property("playlist-pos", (mp.get_property_number("playlist-pos", 0) + 1) % n)
end)

-- l likes what is playing now: the announced piece, never the station's own name shown
-- before the first title lands (watching is empty then, so there is nothing to like).
mp.add_key_binding("l", "like-piece", function()
  local title = watching and watching.title
  if not title then
    say(dim("nothing to like yet"))
    return
  end
  local liked = ask_like(on_air(), title)
  if liked == nil then say(dim("like: droid unreachable"))
  elseif liked then say(rgb("fb8072", "♥ liked"))
  else say(dim("♡ unliked")) end
end)

mp.register_event("end-file", function()
  if timer then timer:kill() end
  watching = nil   -- a new file announces its piece again, even the same one
end)

mp.observe_property("metadata/by-key/icy-title", "string", function(_, title) new_title(title) end)

-- Audiocdn, which serves Jazz24, leaves StreamTitle empty in most metadata chunks and
-- names the piece in a single one, and mpv can miss that chunk: the property then lags by
-- about a minute. The poll reads the stream the way the droid's server does, so the pane
-- catches up by itself. mpv's property stays the fast path, and new_title decides once
-- between the two, since both end in the same watch.
mp.add_periodic_timer(20, function()
  if modal or mp.get_property_bool("pause", false) then return end
  local station = on_air()
  if is_rai(station) then            -- Rai's piece comes from the droid, never from its stream
    local title = ask_droid(station)
    if title then new_title(title) end
    return
  end
  local pos = mp.get_property_number("playlist-pos", 0)
  local url = mp.get_property("playlist/" .. pos .. "/filename", "")
  if url == "" then return end
  local answer = ask_core({ "sniff", station, url })
  local row = answer and answer.titles and answer.titles[1]
  if row and not row.banner then new_title(row.title) end
end)
