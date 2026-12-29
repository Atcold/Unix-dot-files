# para

Tools for the PARA projects, whose notes are in `md-Wiki/Projects`.

- **`task-completion.bash`**: Tab completion for Taskwarrior, sourced by `Mac/bashrc`. After `pro:` it offers every PARA project, its subprojects, and its lessons, and a project's two-letter key also matches. After `ow:` it offers the owners, and after `dep:` the pending tasks. `task 6` shows the top of the task's info, and `task 6,7` shows them as cards.
- **`para-new-demo.sh`**: a demo of `para new "<what I want to work on>"`. Haiku picks a project or lesson from the catalogue and the form is real; the rest prints the commands it would run.
- **`docs/para-plan.tex`**: the plan for the `para` command; `latexmk` builds it into `docs/build/`.
