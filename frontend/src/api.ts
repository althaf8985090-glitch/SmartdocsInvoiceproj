/**
 * Browser calls to the SmartDocs API.
 *
 * The session cookie is HttpOnly. The CSRF cookie is copied into the header
 * on every change. Role values are not sent.
 */

export type Account = {
  id: string;
  full_name: string;
  email: string;
  role: "clerk" | "admin";
  is_active: boolean;
  must_change_password: boolean;
  account_setup_required: boolean;
  phone: string | null;
  date_of_birth: string | null;
};

export type Invoice = {
  id: string;
  uploaded_by: string;
  workflow_status: string;
  validation_status: string;
  version: number;
  original_filename: string;
  mime_type: string;
  sha256: string;
  page_count: number;
  created_at: string;
  supplier_name?: string | null;
  invoice_number?: string | null;
  currency?: string | null;
  grand_total?: string | null;
  uploader_name?: string | null;
  duplicate_found?: boolean;
  error_code?: string | null;
  can_reread?: boolean;
};

export type InvoiceScope = "all" | "approved" | "pending_approval" | "open";

export type HistoryChange = {
  field_name: string | null;
  old_value: string | null;
  new_value: string | null;
};

export type HistoryEvent = {
  id: string;
  action: string;
  summary: string;
  actor_name: string;
  field_name: string | null;
  old_value: string | null;
  new_value: string | null;
  changes?: HistoryChange[] | null;
  reason: string | null;
  invoice_id: string | null;
  created_at: string | null;
};

export type Supplier = {
  id: string;
  registered_name: string;
  tax_registration_number: string | null;
  address: string;
  state: string;
  phone: string;
  email: string;
  po_required: boolean;
  approval_threshold: string | null;
  threshold_currency: string;
  is_active: boolean;
  aliases: string[];
};

export type Customer = {
  id: string;
  registered_name: string;
  tax_registration_number: string | null;
  billing_address: string;
  shipping_address: string;
  state: string;
  is_active: boolean;
};

export type ActiveSupplier = {
  id: string;
  registered_name: string;
  tax_registration_number: string | null;
  address: string;
  state: string;
  phone: string;
  email: string;
};

export type SupplierRequest = {
  id: string;
  registered_name: string;
  tax_registration_number: string | null;
  note: string;
};

export type PurchaseOrder = {
  id: string;
  po_reference: string;
  supplier_id: string;
  supplier_name: string;
  authorised_amount: string | null;
  currency: string;
  status: string;
  issued_on: string | null;
  expires_on: string | null;
  used_by_invoice_id?: string | null;
  used_by_invoice_number?: string | null;
  created_by_name?: string | null;
};

export type Processing = {
  workflow_status: string;
  job_status: string | null;
  error_code: string | null;
  demonstration_data: boolean;
  reused_file?: boolean;
  provider: string | null;
  grand_total: string | null;
  currency: string | null;
  invoice_number_raw: string | null;
  retryable: boolean;
};

export type Finding = {
  rule_code: string;
  severity: string;
  field_name?: string | null;
  message: string;
  resolution_status: string;
  expected_value: string | null;
  actual_value: string | null;
};

export type ReviewField = {
  name: string;
  label: string;
  value: string | null;
  badge: "verified" | "needs_verification";
  reasons: string[];
  correctable: boolean;
  absence?: "left_blank" | "not_applicable" | "unregistered" | null;
};

export type ReviewLineCell = {
  name: string;
  value: string | null;
  badge: "verified" | "needs_verification";
  reasons: string[];
  absence?: "left_blank" | "not_applicable" | "unregistered" | null;
};

export type ReviewLine = {
  number: number;
  status: "verified" | "needs_verification";
  tax_split: "cgst_sgst" | "igst" | "unsplit";
  cells: Record<string, ReviewLineCell>;
};

export type LineSummary = {
  count: number;
  quantity: string | null;
  rate: string | null;
  discount: string | null;
  gst: string | null;
  line_total: string | null;
  invoice_total: string | null;
};

export type ReviewFields = {
  ready: boolean;
  editable: boolean;
  reused_file?: boolean;
  tax_total_approved?: boolean;
  grand_total_approved?: boolean;
  supplier_gstin_approved?: boolean;
  customer_gstin_approved?: boolean;
  supplier_approval?: { amount: string | null; currency: string | null };
  items: ReviewField[];
  lines: ReviewLine[];
  line_summary: LineSummary | null;
};

type ErrorBody = { error?: { code?: string; message?: string } };

function csrfToken(): string {
  const row = document.cookie.split("; ").find((item) => item.startsWith("smartdocs_csrf="));
  return row ? decodeURIComponent(row.slice("smartdocs_csrf=".length)) : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (init.method && init.method !== "GET") {
    headers.set("X-CSRF-Token", csrfToken());
  }
  const response = await fetch(path, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    let message = "The request could not be completed.";
    try {
      const body = (await response.json()) as ErrorBody;
      message = body.error?.message ?? message;
    } catch {
      message = "The request could not be completed.";
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const type = response.headers.get("content-type") ?? "";
  if (!type.includes("json")) {
    return (await response.text()) as T;
  }
  return (await response.json()) as T;
}

export async function login(email: string, password: string): Promise<Account> {
  await request<{ csrf_token: string }>("/api/v1/auth/csrf");
  const signedIn = await request<{ user: Account }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return signedIn.user;
}

export async function currentAccount(): Promise<Account | null> {
  const response = await fetch("/api/v1/auth/me", { credentials: "include" });
  if (response.status === 401) {
    return null;
  }
  if (!response.ok) {
    throw new Error("The account could not be read.");
  }
  return (await response.json()) as Account;
}

export function logout(): Promise<void> {
  return request("/api/v1/auth/logout", { method: "POST" });
}

export function changePassword(currentPassword: string, newPassword: string): Promise<Account> {
  return request("/api/v1/auth/password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export function createEmployee(body: {
  email: string;
  role: "clerk" | "admin";
}): Promise<{ user: Account; temporary_password: string }> {
  return request("/api/v1/admin/users", { method: "POST", body: JSON.stringify(body) });
}

export function setupAccount(body: {
  full_name: string;
  phone: string;
  date_of_birth: string;
  password: string;
  confirm_password: string;
}): Promise<Account> {
  return request("/api/v1/auth/setup", { method: "POST", body: JSON.stringify(body) });
}

export const INVOICE_PAGE_SIZE = 20;

export function listInvoices(
  scope: InvoiceScope = "all",
  page: { offset?: number; number?: string; limit?: number } = {},
): Promise<{ items: Invoice[]; total: number; limit: number; offset: number }> {
  const params = new URLSearchParams({
    limit: String(page.limit ?? INVOICE_PAGE_SIZE),
    offset: String(page.offset ?? 0),
    scope,
  });
  const number = page.number?.trim();
  if (number) {
    params.set("number", number);
  }
  return request(`/api/v1/invoices?${params.toString()}`);
}

export function invoiceHistory(id: string): Promise<{ items: HistoryEvent[] }> {
  return request(`/api/v1/invoices/${id}/history`);
}

export function updateProfile(body: {
  full_name: string;
  phone: string;
  date_of_birth: string;
}): Promise<Account> {
  return request("/api/v1/auth/profile", { method: "PATCH", body: JSON.stringify(body) });
}

export function listStaff(): Promise<Account[]> {
  return request("/api/v1/admin/users");
}

export function updateStaff(
  id: string,
  body: { role?: "clerk" | "admin"; is_active?: boolean },
): Promise<Account> {
  return request(`/api/v1/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}

export function deleteStaff(id: string, pin: string): Promise<void> {
  return request(`/api/v1/admin/users/${id}`, {
    method: "DELETE",
    body: JSON.stringify({ pin }),
  });
}

export function listPurchaseOrders(): Promise<{
  items: PurchaseOrder[];
  suppliers: { id: string; registered_name: string }[];
}> {
  return request("/api/v1/purchase-orders");
}

export function createPurchaseOrder(body: {
  po_reference: string;
  supplier_id: string;
  authorised_amount: string;
  currency: string;
  issued_on: string;
  expires_on: string;
}): Promise<{ id: string }> {
  return request("/api/v1/purchase-orders", { method: "POST", body: JSON.stringify(body) });
}

export function listSuppliers(): Promise<{ items: Supplier[] }> {
  return request("/api/v1/admin/suppliers");
}

export function createSupplier(body: {
  registered_name: string;
  tax_registration_number?: string | null;
  address?: string;
  state?: string;
  phone?: string;
  email?: string;
  po_required: boolean;
  aliases: string[];
  approval_threshold: string;
  threshold_currency: string;
}): Promise<{ id: string }> {
  return request("/api/v1/admin/suppliers", { method: "POST", body: JSON.stringify(body) });
}

export function listActiveSuppliers(): Promise<{ items: ActiveSupplier[] }> {
  return request("/api/v1/parties/suppliers");
}

export function listActiveCustomers(): Promise<{ items: Customer[] }> {
  return request("/api/v1/parties/customers");
}

export function requestSupplier(body: {
  registered_name: string;
  tax_registration_number?: string | null;
  note?: string;
}): Promise<{ id: string }> {
  return request("/api/v1/parties/supplier-requests", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function listCustomers(): Promise<{ items: Customer[] }> {
  return request("/api/v1/admin/customers");
}

export function createCustomer(body: {
  registered_name: string;
  tax_registration_number?: string | null;
  billing_address?: string;
  shipping_address?: string;
  state?: string;
}): Promise<{ id: string }> {
  return request("/api/v1/admin/customers", { method: "POST", body: JSON.stringify(body) });
}

export function updateCustomer(
  id: string,
  body: {
    registered_name: string;
    tax_registration_number?: string | null;
    billing_address: string;
    shipping_address: string;
    state: string;
    is_active: boolean;
  },
): Promise<{ id: string }> {
  return request(`/api/v1/admin/customers/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function listSupplierRequests(): Promise<{ items: SupplierRequest[] }> {
  return request("/api/v1/admin/supplier-requests");
}

export function dismissSupplierRequest(id: string): Promise<{ id: string }> {
  return request(`/api/v1/admin/supplier-requests/${id}/dismiss`, { method: "POST" });
}

export function acceptSupplierRequest(
  id: string,
  body: {
    registered_name: string;
    tax_registration_number?: string | null;
    address?: string;
    state?: string;
    phone?: string;
    email?: string;
    po_required: boolean;
    aliases: string[];
    approval_threshold: string;
    threshold_currency: string;
  },
): Promise<{ id: string }> {
  return request(`/api/v1/admin/supplier-requests/${id}/accept`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateSupplier(
  id: string,
  body: {
    registered_name: string;
    tax_registration_number?: string | null;
    address: string;
    state?: string;
    phone?: string;
    email?: string;
    po_required: boolean;
    aliases: string[];
    is_active: boolean;
    approval_threshold: string;
    threshold_currency: string;
  },
): Promise<{ id: string }> {
  return request(`/api/v1/admin/suppliers/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export const AUDIT_PAGE_SIZE = 25;

export type AuditFeed = {
  items: HistoryEvent[];
  total: number;
  limit: number;
  offset: number;
  counts: Record<"operations" | "upload" | "changes" | "deletion", number>;
};

/** One page of the organisation audit log. `at` and `until` bound one local day. */
export function readAudit(
  page: { offset?: number; group?: string; at?: string; until?: string } = {},
): Promise<AuditFeed> {
  const params = new URLSearchParams({
    limit: String(AUDIT_PAGE_SIZE),
    offset: String(page.offset ?? 0),
  });
  if (page.group) {
    params.set("group", page.group);
  }
  if (page.at) {
    params.set("at", page.at);
  }
  if (page.until) {
    params.set("until", page.until);
  }
  return request(`/api/v1/admin/audit?${params.toString()}`);
}

export async function downloadInvoiceReport(): Promise<void> {
  const response = await fetch("/api/v1/admin/reports/invoices.csv", { credentials: "include" });
  if (!response.ok) {
    throw new Error("The report could not be downloaded.");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "invoices.csv";
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function readInvoice(id: string): Promise<Invoice> {
  return request(`/api/v1/invoices/${id}`);
}

export function deleteInvoice(id: string): Promise<void> {
  return request(`/api/v1/invoices/${id}`, { method: "DELETE" });
}

export function retryProcessing(id: string): Promise<Processing> {
  return request(`/api/v1/invoices/${id}/processing/retry`, { method: "POST" });
}

export function readProcessing(id: string): Promise<Processing> {
  return request(`/api/v1/invoices/${id}/processing`);
}

export function readFields(id: string): Promise<ReviewFields> {
  return request(`/api/v1/invoices/${id}/fields`);
}

export type DuplicateMatch = {
  id: string;
  method: string;
  resolution_status: string;
  blocking: boolean;
  matched_invoice_id: string | null;
  matched_invoice_number: string | null;
};

export function readDuplicates(id: string): Promise<{ items: DuplicateMatch[] }> {
  return request(`/api/v1/invoices/${id}/duplicates`);
}

export function proceedAnyway(id: string, matchId: string, version: number): Promise<void> {
  return request(`/api/v1/invoices/${id}/duplicates/${matchId}/proceed`, {
    method: "POST",
    body: JSON.stringify({ version, reason: "" }),
  });
}

export function readFindings(id: string): Promise<{ items: Finding[] }> {
  return request(`/api/v1/invoices/${id}/findings`);
}

export function uploadInvoice(file: File): Promise<{ id: string }> {
  const body = new FormData();
  body.set("file", file);
  return request("/api/v1/invoices", { method: "POST", body });
}

export function correctInvoice(
  id: string,
  version: number,
  reason: string,
  fields: Record<string, string>,
): Promise<{ version: number; validation_status: string }> {
  return request(`/api/v1/invoices/${id}/corrections`, {
    method: "POST",
    body: JSON.stringify({ version, reason, fields }),
  });
}

export function submitInvoice(id: string, version: number): Promise<void> {
  return request(`/api/v1/invoices/${id}/submit`, {
    method: "POST",
    body: JSON.stringify({ version, reason: "" }),
  });
}

export function decideInvoice(
  id: string,
  version: number,
  decision: string,
  reason: string,
): Promise<void> {
  return request(`/api/v1/invoices/${id}/decision`, {
    method: "POST",
    body: JSON.stringify({ version, decision, reason }),
  });
}

export function dashboard(): Promise<{
  counts: Record<string, number>;
  totals_by_currency: Record<string, string>;
}> {
  return request("/api/v1/dashboard");
}
