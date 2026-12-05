import { Navigate, Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { ClaimsQueuePage } from "./pages/ClaimsQueuePage";
import { LoginPage } from "./pages/LoginPage";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/claims"
        element={
          <RequireAuth>
            <ClaimsQueuePage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/claims" replace />} />
    </Routes>
  );
}
