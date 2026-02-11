# Contract Management System UI

A production-grade ReactJS application for contract management, clause extraction, taxonomy management, connector integration, and alert notifications. Integrates with a FastAPI backend.

## Features
- Contract upload (PDF)
- Metadata tagging (Document Type, Taxonomy)
- List & hierarchical contract views
- Intelligent extraction (metadata, clauses)
- Clause library (add/edit/delete)
- Taxonomy management
- Connector management (Salesforce, DocuSign)
- Alert settings (email, ServiceNow)
- Role-based access (Standard/Admin)

## Tech Stack
- ReactJS (frontend)
- Redux Toolkit (state management)
- React Router v6 (routing)
- MUI (Material UI components)
- Axios (API calls)
- react-pdf (PDF viewing)
- FastAPI (backend, not included here)

## Getting Started

### Prerequisites
- Node.js >= 16.x
- npm or yarn

### Installation
```bash
npm install
# or
yarn install
```

### Running the App
```bash
npm start
# or
yarn start
```

The app will run at http://localhost:3000

### Connecting to FastAPI Backend
- Update the API base URL in `src/api/index.ts` to match your FastAPI server (default: `http://localhost:8000/api`).
- Ensure CORS is enabled on the FastAPI backend.

## Folder Structure
```
src/
  api/                # API service layer
  assets/             # Images, icons, styles
  components/         # Reusable UI components
  features/
    auth/             # Login, role management
    contracts/        # Upload, list, details, extraction, PDF
    clauses/          # Clause library
    taxonomies/       # Taxonomy management
    connectors/       # Connector management
    alerts/           # Alert settings
  layouts/            # MainLayout, AuthLayout
  routes/             # Route definitions
  store/              # Redux slices or Zustand stores
  utils/              # Helpers, constants
  App.tsx
  main.tsx
  index.css
```