BIN   := $(HOME)/.local/bin
TOOLS := audio/audio-pipe.py audio/nd.py audio/slsk-fetch.py audio/spotrec.py cucina/cucina \
         maclink/maclink.py pane-card/pane-card.py pane-send/pane-send.py pdf-show/pdf-show radio/radio \
         slides/slides.py spark/spark.py stuck/stuck.py wacli/wacli
NAMES := $(basename $(notdir $(TOOLS)))

.DEFAULT_GOAL := help

# The tool is the word after the command, make install pdf-show; with no tool, the command
# works on every tool. Every word is also a goal, so each tool is a target that does nothing.
PICKED := $(filter $(NAMES),$(MAKECMDGOALS))
$(NAMES): ; @:

# A word that is neither a command nor a tool is a mistyped tool.
UNKNOWN = $(filter-out install uninstall list help $(NAMES),$(MAKECMDGOALS))
ifneq ($(UNKNOWN),)
  $(error No tool called $(UNKNOWN): it is one of: $(NAMES))
endif

# Each tool as name=script, the link's name and the file it points to.
PAIRS = $(foreach n,$(or $(PICKED),$(NAMES)),$(n)=$(CURDIR)/$(filter %/$(n) %/$(n).py,$(TOOLS)))

install:
	@mkdir -p $(BIN)
	@for p in $(PAIRS); do n=$${p%%=*} f=$${p#*=}; \
	  ln -sf "$$f" "$(BIN)/$$n" && echo "$(BIN)/$$n -> $$f"; done

# Only a link that points here is removed, so a same-named tool from elsewhere stays.
uninstall:
	@for p in $(PAIRS); do n=$${p%%=*} f=$${p#*=}; \
	  if [ "$$(readlink "$(BIN)/$$n")" = "$$f" ]; then rm "$(BIN)/$$n" && echo "removed $(BIN)/$$n"; fi; done

# Green when the link points here, red when it is missing or points elsewhere; colour only on
# a terminal, so piped output stays plain text.
list:
	@if [ -t 1 ]; then g=$$(tput setaf 2); r=$$(tput setaf 1); n0=$$(tput sgr0); fi; \
	for p in $(PAIRS); do n=$${p%%=*} f=$${p#*=}; \
	  if [ "$$(readlink "$(BIN)/$$n")" = "$$f" ]; then printf "$${g}%-12s installed$${n0}\n" $$n; \
	  elif [ -e "$(BIN)/$$n" ]; then printf "$${r}%-12s another file$${n0}\n" $$n; \
	  else printf "$${r}%-12s missing$${n0}\n" $$n; fi; done

# Bold and cyan only on a terminal, so piped help stays plain text.
help:
	@if [ -t 1 ]; then b=$$(tput bold); c=$$(tput setaf 6); n=$$(tput sgr0); fi; \
	printf "$${b}<tool>$${n}                    one of $${c}make list$${n}; leave it out for every tool\n\n"; \
	printf "$${c}make install$${n} $${b}<tool>$${n}       link it into ~/.local/bin, on the PATH\n"; \
	printf "$${c}make uninstall$${n} $${b}<tool>$${n}     remove that link\n\n"; \
	printf "$${c}make list$${n}                 the tools, and whether each is installed\n"; \
	printf "$${c}make help$${n}                 this list; also plain make\n"

.PHONY: install uninstall list help $(NAMES)  # a tool shares its name with its folder
