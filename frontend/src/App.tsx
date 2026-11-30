import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router";

import { currentAccount, logout, type Account } from "./api";
import { Shell } from "./layout/Shell";
import { LoginPage } from "./pages/LoginPage";
import { AccountSetup, PasswordChange } from "./pages/AccessForms";
import { InvoicePage } from "./pages/InvoicePage";
import { ProfilePage } from "./pages/ProfilePage";
import { AllInvoicesPage } from "./pages/admin/AllInvoicesPage";
import { AuditPage } from "./pages/admin/AuditPage";
import { CustomersPage } from "./pages/admin/CustomersPage";
import { SuppliersPage } from "./pages/admin/SuppliersPage";
import { TeamPage } from "./pages/admin/TeamPage";
import { ClerkDashboard, MyInvoicesPage } from "./pages/clerk/ClerkPages";
import { PurchaseOrdersPage } from "./pages/PurchaseOrdersPage";

const queryClient = new QueryClient();

/**
 * Role workspaces. Sign-in still uses the existing session. Each screen
 * reads the live API and does not invent a validation result.
 */
export default function App(): ReactElement {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Workspace />}>
            <Route index element={<HomeRedirect />} />
            <Route path="invoices/:invoiceId" element={<InvoiceRoute />} />
            <Route path="people" element={<Navigate to="/admin/team" replace />} />
            <Route
              path="admin/invoices"
              element={
                <AdminRoute>
                  <AllInvoicesPage />
                </AdminRoute>
              }
            />
            <Route
              path="admin/approved"
              element={
                <AdminRoute>
                  <Navigate to="/admin/invoices?show=approved" replace />
                </AdminRoute>
              }
            />
            <Route
              path="admin/approvals"
              element={
                <AdminRoute>
                  <Navigate to="/admin/invoices?show=pending" replace />
                </AdminRoute>
              }
            />
            <Route
              path="admin/suppliers"
              element={
                <AdminRoute>
                  <SuppliersPage />
                </AdminRoute>
              }
            />
            <Route
              path="admin/customers"
              element={
                <AdminRoute>
                  <CustomersPage />
                </AdminRoute>
              }
            />
            <Route
              path="admin/purchase-orders"
              element={
                <AdminRoute>
                  <PurchaseOrdersPage />
                </AdminRoute>
              }
            />
            <Route
              path="admin/team"
              element={
                <AdminRoute>
                  <TeamRoute />
                </AdminRoute>
              }
            />
            <Route
              path="admin/audit"
              element={
                <AdminRoute>
                  <AuditPage />
                </AdminRoute>
              }
            />
            <Route
              path="admin/settings"
              element={
                <AdminRoute>
                  <ProfileRoute />
                </AdminRoute>
              }
            />
            <Route
              path="clerk"
              element={
                <ClerkRoute>
                  <ClerkDashboard />
                </ClerkRoute>
              }
            />
            <Route
              path="clerk/invoices"
              element={
                <ClerkRoute>
                  <MyInvoicesPage />
                </ClerkRoute>
              }
            />
            <Route
              path="clerk/purchase-orders"
              element={
                <ClerkRoute>
                  <PurchaseOrdersPage />
                </ClerkRoute>
              }
            />
            <Route
              path="clerk/profile"
              element={
                <ClerkRoute>
                  <ProfileRoute />
                </ClerkRoute>
              }
            />
            <Route path="*" element={<HomeRedirect />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

function Workspace(): ReactElement {
  const account = useQuery({ queryKey: ["me"], queryFn: currentAccount });
  if (account.isPending) {
    return <LoginPage checking />;
  }
  if (!account.data) {
    return <LoginPage onSuccess={() => void account.refetch()} />;
  }
  const signedIn = account.data;
  const locked = signedIn.account_setup_required || signedIn.must_change_password;
  return (
    <Shell
      account={signedIn}
      locked={locked}
      onLogout={() => void logout().then(() => account.refetch())}
    >
      {signedIn.account_setup_required ? (
        <AccountSetup onDone={() => void account.refetch()} />
      ) : signedIn.must_change_password ? (
        <PasswordChange onDone={() => void account.refetch()} />
      ) : (
        <Outlet />
      )}
    </Shell>
  );
}

function HomeRedirect(): ReactElement {
  const account = useSignedIn();
  if (!account) {
    return <p className="ledger-note">Loading your workspace.</p>;
  }
  return <Navigate to={account.role === "admin" ? "/admin/invoices" : "/clerk"} replace />;
}

function AdminRoute({ children }: { children: ReactElement }): ReactElement {
  const account = useSignedIn();
  if (!account) {
    return <p className="ledger-note">Loading your workspace.</p>;
  }
  if (account.role !== "admin") {
    return <Navigate to="/clerk" replace />;
  }
  return children;
}

function ClerkRoute({ children }: { children: ReactElement }): ReactElement {
  const account = useSignedIn();
  if (!account) {
    return <p className="ledger-note">Loading your workspace.</p>;
  }
  if (account.role !== "clerk") {
    return <Navigate to="/admin/invoices" replace />;
  }
  return children;
}

function InvoiceRoute(): ReactElement {
  const account = useSignedIn();
  return account ? (
    <InvoicePage account={account} />
  ) : (
    <p className="ledger-note">Loading your workspace.</p>
  );
}

function TeamRoute(): ReactElement {
  const account = useSignedIn();
  return account ? (
    <TeamPage account={account} />
  ) : (
    <p className="ledger-note">Loading your workspace.</p>
  );
}

function ProfileRoute(): ReactElement {
  const account = useSignedIn();
  return account ? (
    <ProfilePage account={account} />
  ) : (
    <p className="ledger-note">Loading your workspace.</p>
  );
}

function useSignedIn(): Account | null {
  const account = useQuery({ queryKey: ["me"], queryFn: currentAccount });
  return account.data ?? null;
}
