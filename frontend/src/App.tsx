import { Navigate, Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { Layout } from "./components/Layout";
import { ClaimDetailPage } from "./pages/ClaimDetailPage";
import { ClaimsQueuePage } from "./pages/ClaimsQueuePage";
import { LoginPage } from "./pages/LoginPage";
import { NewClaimPage } from "./pages/NewClaimPage";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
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
      </Route>
      <Route path="*" element={<Navigate to="/claims" replace />} />
    </Routes>
  );
}
