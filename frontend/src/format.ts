/**
 * Display helpers for the role screens.
 *
 * Money stays a decimal string from the API. These functions never parse an
 * amount into a JavaScript number.
 */

const WORKFLOW_LABELS: Record<string, string> = {
  UPLOADED: "Uploaded",
  PROCESSING: "Reading",
  PROCESSING_FAILED: "Needs another read",
  PENDING_REVIEW: "Ready to check",
  PENDING_APPROVAL: "Waiting for approval",
  RETURNED_FOR_CORRECTION: "Returned",
  APPROVED: "Approved",
  REJECTED: "Rejected",
};

const FIELD_LABELS: Record<string, string> = {
  full_name: "Name",
  phone: "Phone number",
  date_of_birth: "Date of birth",
  role: "Role",
  is_active: "Activation",
  email: "Email",
  registered_name: "Supplier name",
  sha256: "File fingerprint",
  invoice_number_raw: "Invoice number",
  invoice_date_raw: "Invoice date",
  invoice_date_confirmed: "Invoice date confirmation",
  invoice_type: "Invoice type",
  due_date: "Due date",
  place_of_supply: "Place of supply",
  reverse_charge: "Reverse charge",
  currency: "Currency",
  po_reference_raw: "Purchase order",
  supplier_name_reviewed: "Supplier name",
  supplier_tax_number_reviewed: "Supplier GSTIN",
  supplier_address: "Supplier address",
  supplier_state: "Supplier state",
  supplier_phone: "Supplier phone",
  supplier_email: "Supplier email",
  customer_name: "Customer name",
  customer_gstin: "Customer GSTIN",
  customer_billing_address: "Billing address",
  customer_shipping_address: "Shipping address",
  customer_state: "Customer state",
  subtotal: "Subtotal (without GST)",
  discount_amount: "Total discount",
  taxable_amount: "Total taxable amount",
  cgst_amount: "CGST",
  sgst_amount: "SGST",
  igst_amount: "IGST",
  tax_total: "Total GST",
  tax_total_approved: "Total GST approval",
  grand_total_approved: "Grand total approval",
  supplier_gstin_approved: "Supplier GSTIN approval",
  customer_gstin_approved: "Customer GSTIN approval",
  additional_charges: "Additional charges",
  grand_total: "Grand total",
  amount_in_words: "Amount in words",
  payment_terms: "Payment terms",
  payment_status: "Payment status",
  payment_method: "Payment method",
};

const LINE_LABELS: Record<string, string> = {
  description: "item",
  hsn: "HSN/SAC",
  quantity: "quantity",
  unit: "unit",
  rate: "rate",
  discount: "discount",
  taxable: "taxable value",
  gst_rate: "GST rate",
  gst: "GST amount",
  cgst: "CGST",
  sgst: "SGST",
  igst: "IGST",
  total: "total",
};

export function workflowLabel(status: string): string {
  return WORKFLOW_LABELS[status] ?? status;
}

export function fieldLabel(field: string | null): string {
  if (!field) {
    return "Field";
  }
  const line = /^line_(\d+)_(.+)$/.exec(field);
  if (line) {
    return `Line ${line[1]} ${LINE_LABELS[line[2]] ?? line[2]}`;
  }
  return FIELD_LABELS[field] ?? field.replaceAll("_", " ");
}

/** Format a stored timestamp for display. */
export function formatWhen(value: string | null | undefined): string {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

export type AuditGroup = "operations" | "upload" | "changes" | "deletion";

/** Return whether the field is a supplier or customer GSTIN. */
export function isGstinField(name: string): boolean {
  return name === "supplier_tax_number_reviewed" || name === "customer_gstin";
}

const READ_FAILURES: Record<string, string> = {
  gemini_unavailable: "The reader was unavailable.",
  ocr_unavailable: "Text recognition is unavailable.",
  extraction_schema_rejected: "The reader returned a result that could not be stored.",
  extraction_failed: "The document could not be read.",
  job_lock_expired: "The read took too long and was stopped.",
  unreadable_document:
    "This document is unreadable or corrupt. Upload a clearer copy of the invoice.",
  gemini_not_configured: "The reader is not available.",
  document_missing: "The stored file could not be opened.",
};

/** Sentence shown when a document read fails. */
export function readFailure(code: string | null | undefined): string | null {
  if (!code) {
    return null;
  }
  return READ_FAILURES[code] ?? "The document could not be read.";
}

/** Format a currency code and an amount string. */
export function formatMoney(
  currency: string | null | undefined,
  amount: string | null | undefined,
): string {
  if (!amount) {
    return "Amount not read yet";
  }
  return `${currency ?? ""} ${amount}`.trim();
}
