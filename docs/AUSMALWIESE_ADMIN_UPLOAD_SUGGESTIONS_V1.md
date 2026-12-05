# ADMIN upload suggestions (#1576, #1580)

Upload a ZIP in Add pages. Each image preview shows a title-based Category/Topic suggestion or a reason for manual review. Check the actual images; the algorithm does not recognize pixels or classify images from the ZIP filename.

- If every image independently supports the same unique Category, ADMIN preselects that Category. It selects a Topic only if every image also supports the same unique linked Topic. If Topics differ or remain unresolved, no Topic is selected. If Categories differ or any Category is unknown, no shared metadata is preselected. Categories and Topics are still shared across the ZIP; choose them manually or split mixed files.
- German whole-word and bounded compound matching uses normalized labels, IDs and reviewed legacy terms from the validated managed registries. A small explicit dictionary of linking forms and compound heads supports forms such as Weihnachtsanhänger, Weihnachtsanhaengern, Weihnachts-Anhänger and Bärenfamilie. Unknown compounds and arbitrary substrings do not match. The dictionary is lexical evidence, not a second taxonomy.
- Generic footwear aliases alone do not establish Nikolaus. Explicit Nikolaus or Nikolausstiefel still matches a real linked Nikolaus Topic. Ordinary winter context (Wintertiere, Winteranhänger) supports the validated seasonal Category only if that Category exists and has a verified seasonal link; it does not invent a Winter Topic or infer Weihnachten from Winter. A real linked Winter Topic can be suggested. Conflicting Category evidence remains manual.

Editing a title invalidates automatic selections; Recalculate suggestions uses current titles and never overwrites your manual selection. New ZIPs discard earlier ZIP selections. Unavailable or inconsistent registries produce no automatic selection; refresh ADMIN and review manually. Existing Publish, print-master, job payload, auth and taxonomy validation are unchanged.

Source: `ops/admin/coloring-pages/index.html`; offline regression: `node tests/test-coloring-pages-admin-navigation.cjs`. No external AI or model; existing protected taxonomy reads only. LIVE rollout requires separate owner authority.

Design references: [dictionary-based compound splitting](https://docs.opensearch.org/3.9/analyzers/token-filters/dictionary-decompounder/), [hyphenation and dictionary validation](https://www.elastic.co/docs/reference/text-analysis/analysis-hyp-decomp-tokenfilter), [WCAG status messages](https://www.w3.org/WAI/WCAG21/Understanding/status-messages.html). No search engine dependency is introduced.
