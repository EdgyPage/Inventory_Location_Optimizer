# Choose which hooks, gates and agents survive

Type: grilling
Status: open

## Question

HITL. Of the five end-of-turn hooks, the pre-write, session-start and pre-compact hooks, the eleven
gates and the twelve agents, which stay, which move to commit, push or nightly, and which go?

Known: the architecture hook costs 53 s a turn; the memory hooks mirror a file store that has since
moved to the user's Claude account; agents already name model aliases; the settings file carries a
long list of one-off command permissions, some of them broad git ones. The sibling repos run no
end-of-turn hook at all, one drift review per push, and two review agents (Standards, Spec).
