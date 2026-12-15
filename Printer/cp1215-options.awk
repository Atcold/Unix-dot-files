# Wrapper flags for one job, read from the queue's PPD the way foomatic-rip does.
# Every *FoomaticRIPOption takes the job's choice, or else the PPD's default; its
# *FoomaticRIPOptionSetting (a list of choices) or *FoomaticRIPOptionPrototype
# (a number) gives the flag. Usage: awk -v opts="$5" -f cp1215-options.awk "$PPD"

function unquote(s) { sub(/^[^"]*"/, "", s); sub(/"[^"]*$/, "", s); return s }

BEGIN {
  n = split(opts, words, " ")
  for (i = 1; i <= n; i++) {
    eq = index(words[i], "=")
    if (eq) job[substr(words[i], 1, eq - 1)] = substr(words[i], eq + 1)
  }
  # The macOS print dialog also sends IPP names for its own controls
  if (!("Duplex" in job) && ("sides" in job)) {
    if (job["sides"] == "two-sided-long-edge") job["Duplex"] = "DuplexNoTumble"
    else if (job["sides"] == "two-sided-short-edge") job["Duplex"] = "DuplexTumble"
    else job["Duplex"] = "None"
  }
  if (!("ColorMode" in job) && ("print-color-mode" in job))
    job["ColorMode"] = job["print-color-mode"] == "monochrome" ? "Monochrome" : "Color"
}

/^\*FoomaticRIPOption [A-Za-z0-9]+:/ {
  name = $2; sub(/:$/, "", name)
  order[++count] = name; type[name] = $3
}
/^\*Default[A-Za-z0-9]+:/ {
  key = $1; sub(/^\*Default/, "", key); sub(/:$/, "", key); def[key] = $2
}
/^\*FoomaticRIPOptionPrototype / {
  key = $2; sub(/:$/, "", key); proto[key] = unquote($0)
}
/^\*FoomaticRIPOptionSetting / {
  key = $2; sub(/:$/, "", key); line = $0
  while (gsub(/"/, "\"", line) < 2 && (getline more) > 0) line = line " " more
  value = unquote(line); gsub(/&&/, "", value); setting[key] = value
  split(key, kv, "="); choices[kv[1]] = choices[kv[1]] " " kv[2]
}

END {
  # PageSize can come only as the dialog's paper name, such as iso_a4_210x297mm
  if (!("PageSize" in job) && ("media" in job)) {
    m = tolower(job["media"]); best = ""
    split(choices["PageSize"], sizes, " ")
    for (i in sizes)
      if (sizes[i] != "" && index(m, tolower(sizes[i])) && length(sizes[i]) > length(best)) best = sizes[i]
    if (best != "") job["PageSize"] = best
  }
  for (i = 1; i <= count; i++) {
    name = order[i]
    value = (name in job) ? job[name] : def[name]
    if (name in proto) {
      flag = proto[name]; sub(/%s/, value, flag)
    } else {
      flag = setting[name "=" value]
      if (flag == "" && !((name "=" value) in setting)) flag = setting[name "=" def[name]]
      # An option with one choice and no menu, such as PrinterType, always applies
      if (flag == "" && split(choices[name], only, " ") == 1) flag = setting[name "=" only[1]]
    }
    printf "%s ", flag
  }
  print ""
}
