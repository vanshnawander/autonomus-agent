# Dashboard

React and TypeScript console for the orchestrator. The built files in `dist/` are served by the orchestrator itself.

```bash
npm install
npm run dev      # http://localhost:5173, API calls are proxied to the orchestrator on port 8765
npm run build    # type check, then write dist/
npm run lint
```

`docs/UI_GUIDE.md` in the repository root describes every screen.

## Layout

| Path | Contents |
|---|---|
| `src/app/` | Header, sidebar, command palette; `nav.ts` lists the pages |
| `src/features/<name>/` | One folder per area: its page, parts and data hooks |
| `src/components/` | Primitives shared by features: table, tabs, dialog, chips, panels, notices |
| `src/hooks/` | Data fetching, streams, actions with feedback, theme |
| `src/lib/api/` | One client module per backend area, merged into `apiClient` |
| `src/lib/` | Types, wording, event descriptions, pipeline state, project templates |
| `src/styles/` | One stylesheet per area; colours and sizes live in `tokens.css` |

To add a page: create it in `src/features/`, add its route in `src/App.tsx` and its link in `src/app/nav.ts`. The command palette picks it up from there.
