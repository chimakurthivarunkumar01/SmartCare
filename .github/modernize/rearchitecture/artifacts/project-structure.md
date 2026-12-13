# Existing project structure

The project is a small full-stack hospital appointment prototype with a React client, Express API, SQL schema, legacy static HTML demo, and one optional Java utility.

## Functional areas

- Authentication: login and self-registration in `frontend/src/pages/LoginPage.tsx` and `backend/src/routes/authRoutes.ts`.
- Appointments: patient booking/listing and doctor status actions.
- Doctors: listing and profile lookup.
- Administration: aggregate appointment/user counts.
- Medical records: a Mongoose model exists but is not connected to a route.
- Legacy static site: root HTML/CSS/JavaScript pages coexist with the React client and contain demo-only interactions.

## Layers and entry points

- Frontend: `frontend/src/index.tsx` mounts the React app; `frontend/src/App.tsx` maps six paths to page components. `frontend/public/index.html` contains the root element.
- API: `backend/src/server.ts` creates the Express listener and mounts four route modules. Route handlers query MySQL directly; there is no separate service or repository layer.
- Persistence: `database/schema.sql` defines MySQL tables; `backend/src/config/database.ts` creates a MySQL pool and a MongoDB connector.
- Optional utility: `java-services/ReportGenerator.java` is not wired into the runtime.

## Source file counts

- Backend: 8 TypeScript source files — 1 server, 4 route modules, 1 middleware, 1 database config, and 1 Mongoose model.
- Frontend: 15 source files under `frontend/src` — 6 page components, 4 page/dashboard stylesheets, app/global styles, app/router entry files, and CRA type declarations.
- Database: 1 SQL schema.
- Root demo: 7 HTML pages, 1 JavaScript file, and 1 stylesheet.
- Java utility: 1 Java source file.

## Project classification

Full-stack application; the React/Express app and legacy static demo are both launchable paths today.
