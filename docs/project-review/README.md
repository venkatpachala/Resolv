# Project review (PRITAM.EXE)

Written 20 Dec 2026 against `main` at commit `5c4b224`.

| File | What it is |
|---|---|
| [Resolv_Project_Report.pdf](Resolv_Project_Report.pdf) | 23-page report: every file, storage, auth, flows that work or not, loopholes by severity, UI and branding, target production design, services per part, local-to-production workflow, two-developer process, first-steps plan |
| [resolv-system-design.excalidraw](resolv-system-design.excalidraw) | Editable diagrams (open with File > Open at excalidraw.com): production design, agent turn, local stack, dev pipeline |
| [production.png](production.png), [agentic.png](agentic.png), [local.png](local.png), [pipeline.png](pipeline.png) | The same four diagrams as images |

## Excalidraw link

https://excalidraw.com/#json=uMmg51iDwPxhgL5eFFT8y,o-di_666M12NxYnCkce4JA

The link opens an editable copy in the browser. If it ever stops working, use the `.excalidraw` file above.

## Notes

- Tests run for the review: backend 149/149 passed; frontend typecheck passed, 191/197 tests passed (2 failures are Windows symlink permissions); voice tests not run.
- Nothing was tested against real Shopify, Stripe, Gmail or OpenAI accounts.
