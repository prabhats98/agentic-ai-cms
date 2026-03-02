import { Routes, Route, Navigate, useParams } from "react-router-dom";
import MainLayout from "./layouts/MainLayout";
import LoginPage from "./features/auth/LoginPage";
import AuthCallback from "./features/auth/AuthCallback";
import { ContractListPage } from "./features/contracts/ContractListPage";
import ContractDetailsTabs from "./features/contracts/ContractDetailsPage";
import ContractCreationPage from "./features/contracts/ContractCreationPage";
import TemplateContractCreationPage from "./features/contracts/TemplateContractCreationPage";
import ValidationRulesPage from "./features/contracts/ValidationRulesPage";
import { ClauseLibraryPage } from "./features/clauses/ClauseLibraryPage";
import { TaxonomyPage } from "./features/taxonomies/TaxonomyPage";
import { ConnectorsPage } from "./features/connectors/ConnectorsPage";
import PipelineBuilderPage from "./features/pipeline-builder/PipelineBuilderPage";
import AgenticPipelinesPage from "./features/pipeline-builder/AgenticPipelinesPage";
import AgentCreationPage from "./features/agents/AgentCreationPage";
import AgentsListPage from "./features/agents/AgentsListPage";
import MCPPage from "./features/mcp/MCPPage";
import ProtectedRoute from "./features/auth/ProtectedRoute";

// Wrapper component to extract id from URL params
function ContractDetailsWrapper() {
  const { id } = useParams<{ id: string }>();
  if (!id) return null;
  return <ContractDetailsTabs id={id} />;
}

export default function App() {
  console.log('[App] Rendering, current location:', window.location.pathname + window.location.search);
  
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth-callback" element={<AuthCallback />} />
      <Route element={<MainLayout />}>
        <Route
          path="contracts"
          element={<ProtectedRoute><ContractListPage /></ProtectedRoute>}
        />
        <Route
          path="contracts/:id"
          element={<ProtectedRoute><ContractDetailsWrapper /></ProtectedRoute>}
        />
        <Route
          path="contract-creation"
          element={<ProtectedRoute><ContractCreationPage /></ProtectedRoute>}
        />
        <Route
          path="from-template"
          element={<ProtectedRoute><TemplateContractCreationPage /></ProtectedRoute>}
        />
        <Route
          path="validation-rules"
          element={<ProtectedRoute><ValidationRulesPage /></ProtectedRoute>}
        />
        <Route
          path="clauses"
          element={<ProtectedRoute><ClauseLibraryPage /></ProtectedRoute>}
        />
        <Route
          path="taxonomies"
          element={<ProtectedRoute><TaxonomyPage /></ProtectedRoute>}
        />
        <Route
          path="connectors"
          element={<ProtectedRoute><ConnectorsPage /></ProtectedRoute>}
        />
        <Route
          path="pipeline-builder"
          element={<ProtectedRoute><PipelineBuilderPage /></ProtectedRoute>}
        />
        <Route
          path="agentic-pipelines"
          element={<ProtectedRoute><AgenticPipelinesPage /></ProtectedRoute>}
        />
        <Route
          path="agents"
          element={<ProtectedRoute><AgentCreationPage /></ProtectedRoute>}
        />
        <Route
          path="agents-list"
          element={<ProtectedRoute><AgentsListPage /></ProtectedRoute>}
        />
        <Route
          path="mcp"
          element={<ProtectedRoute><MCPPage /></ProtectedRoute>}
        />
        <Route path="*" element={<Navigate to="contracts" />} />
      </Route>
    </Routes>
  );
} 