# Existing technology stack

## Frontend

- React 18.2 with TypeScript 4.9.5, React Router 6.20, Axios 1.6.2, and Create React App (`react-scripts` 5.0.1).
- CSS is handwritten; Tailwind and Recharts are not configured.
- The frontend manifest has no Node engine requirement. `npm start` and `npm run build` use CRA.

## Backend

- Node.js/TypeScript, Express 4.18, MySQL2 3.6, Mongoose 8.0, JWT 9.0, bcryptjs 2.4, dotenv 16.3, Nodemailer 6.9.
- TypeScript is 5.3.3; `ts-node-dev` 2.0 runs development mode.
- The project has no Node engine requirement. Database libraries are present, but runtime startup does not establish database connections explicitly.

## Other source and persistence

- MySQL schema is in `database/schema.sql`.
- MongoDB has one Mongoose medical-record model; the server does not call its connector.
- `java-services/ReportGenerator.java` is a standalone utility; no Maven/Gradle project or invocation is configured.
- Root static pages use HTML/CSS/JavaScript and external Google Fonts/Unsplash resources.

## Build and observed constraints

- Frontend and backend builds passed after dependency installation in the current environment.
- CRA 5 uses an older webpack toolchain; its dependency audit reported vulnerabilities, including a critical finding in the full frontend dependency tree. Backend production dependency audit reported a high-severity Nodemailer issue.
- There is no configured Tailwind, API client abstraction, test suite, Python runtime configuration, or migration tool in the existing project.
