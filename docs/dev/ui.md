# UI

The frontend is a React 19 + TypeScript single-page app inside `pywebview`, styled with Tailwind CSS 4. Server state lives in React Query (`@tanstack/react-query`), UI state in Zustand (`shared/store/ui-store.ts`), and all backend calls go through `shared/api-client/bridge.ts`.

## Shell layout

```text
App
├── Sidebar (228px, bg-base)
│   ├── brand header
│   ├── nav: Quests / Running / Catalogue / Library
│   ├── Settings
│   ├── version row (navigates to Settings when an update is available)
│   └── Discord status + running simulator count
├── main (bg-canvas, wrapped in ErrorBoundary keyed by active page)
│   ├── PageHeader (title, subtitle, mode badge, actions)
│   ├── Toolbar (search, filters, selection actions)
│   └── scroll region
└── Toasts (bottom-right)
```

`ErrorBoundary` (`shared/components/ErrorBoundary.tsx`) catches render failures per tab and provides a reload button plus collapsible error details so a view bug never blanks the window.

## Pages

- **Quests (`modules/quests/`)**:
  - Header shows the active mode chip (**Game simulator** or **Direct Discord**, linking to Settings), Orb balance when connected, and Refresh.
  - When Discord is **not patched**: renders `CatalogueQuestPanel` with a 3-step quick guide, an **Open Discord Quests** shortcut, an optional patch button, active simulator runs, a duration picker (`15 min`, `30 min`, `60 min`, `Until stopped`), and instant search over Library + Catalogue games.
  - When Discord **is patched**: renders the warning banner if Discord flagged `suspended_until`, `QuestToolbar`, bulk selection bar, and `QuestRow` items (including `In library` chips and `+ Library` actions).
- **Running (`modules/running/`)**:
  - Displays active play/video runs and pending Games/Videos lanes (including `watch_mobile` under Videos).
  - Works in both patched and unpatched Game simulator modes whenever a quest run or queue is active.
- **Catalogue (`modules/catalogue/`)**:
  - Virtualized (`useVirtualRows`), paginated at 200 rows per SQL page, searchable by game name or `.exe` path with a 220 ms debounce.
- **Library (`modules/library/`)**:
  - Lists saved games (from Catalogue or Quests) with Start/Stop, batch remove, Repair, and Stop all.
- **Settings (`modules/settings/`)**:
  - Uses `useRefresh` and its own `useQuestPrefs()` query so refreshing and editing settings stay responsive even when Discord is unpatched.
  - Ordered by priority: **Quest runs** (`QuestRunPanel`), **Updates** (`UpdatesPanel` with live download/verify progress bar), and **Discord connection (optional)** with collapsible technical shortcut details.

## Events and updates

`useDcglEvents` (`shared/hooks/useDcglEvents.ts`) listens for backend `dcgl` events:
- `quest_progress` patches individual quest progress bars directly in cache.
- `update_progress` drives the live download/verify/restart progress bar in `UpdatesPanel`.
- `library_changed` and `quests_changed` invalidate affected React Query keys.

## Accessibility

- Semantic controls (`aria-current="page"`, `role="switch"`, `role="checkbox"`, `role="progressbar"`, `role="dialog"` with `aria-modal="true"`).
- Keyboard focus trapping and `Escape` handling in dialogs and menus.
- Visible `:focus-visible` outlines and `prefers-reduced-motion` support. See [ACCESSIBILITY.md](../../ACCESSIBILITY.md).
