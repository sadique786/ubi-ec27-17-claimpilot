import { Navigate, Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { Layout } from "./components/Layout";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { ChatPage } from "./pages/ChatPage";
import { ClaimDetailPage } from "./pages/ClaimDetailPage";
import { ClaimsQueuePage } from "./pages/ClaimsQueuePage";
import { DataQualityPage } from "./pages/DataQualityPage";
import { LoginPage } from "./pages/LoginPage";
import { NewClaimPage } from "./pages/NewClaimPage";
import { OverviewPage } from "./pages/OverviewPage";
import { StatusPage } from "./pages/StatusPage";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      {/* For customers: no login, and not part of the staff screens. */}
      <Route path="/status" element={<StatusPage />} />
      {/* Every screen inside this route needs a signed-in user and gets the menu. */}
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/claims" element={<ClaimsQueuePage />} />
        <Route path="/claims/new" element={<NewClaimPage />} />
        <Route path="/claims/:claimId" element={<ClaimDetailPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/overview" element={<OverviewPage />} />
        <Route path="/data-quality" element={<DataQualityPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/claims" replace />} />
    </Routes>
  );
}
