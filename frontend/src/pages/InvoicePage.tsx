import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type ReactElement } from "react";
import { useNavigate, useParams } from "react-router";

import {
  correctInvoice,
  createPurchaseOrder,
  decideInvoice,
  deleteInvoice,
  listActiveCustomers,
  listActiveSuppliers,
  listPurchaseOrders,
  readFields,
  readFindings,
  readInvoice,
  readProcessing,
  requestSupplier,
  submitInvoice,
  type Account,
  type ActiveSupplier,
  type Customer,
  type PurchaseOrder,
  type ReviewField,
} from "../api";
import { CompareDialog } from "../components/CompareDialog";
import { DateField } from "../components/DateField";
import { InvoiceLog } from "../components/InvoiceLog";
import { ReviewWorkspace } from "../components/ReviewWorkspace";
import { isGstinField, readFailure } from "../format";

/**
 * Invoice check screen. The original file stays beside the detail, line, validation,
 * and history tabs. Approval is offered only to an administrator who did not upload
 * the invoice.
 */
export function InvoicePage({ account }: { account: Account }): ReactElement {
  const { invoiceId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const invoice = useQuery({
    queryKey: ["invoice", invoiceId],
    queryFn: () => readInvoice(invoiceId),
  });
  const processing = useQuery({
    queryKey: ["processing", invoiceId],
    queryFn: () => readProcessing(invoiceId),
    refetchInterval: (query) => {
      const status = query.state.data?.workflow_status;
      return status === "UPLOADED" || status === "PROCESSING" ? 2000 : false;
    },
  });
  const status = processing.data?.workflow_status ?? invoice.data?.workflow_status ?? "";
  const waiting = status === "UPLOADED" || status === "PROCESSING";
  const findings = useQuery({
    queryKey: ["findings", invoiceId],
    queryFn: () => readFindings(invoiceId),
    enabled: !waiting,
  });
  const openFindings = findings.data?.items ?? [];
  const duplicateOpen = openFindings.some(
    (item) => item.rule_code.startsWith("duplicate_") && item.resolution_status === "open",
  );
  const checksClear = invoice.data?.validation_status === "SAFE_TO_APPROVE" && !duplicateOpen;
  const documentError = openFindings.find(
    (item) => item.rule_code === "document_not_invoice" || item.rule_code === "unreadable_document",
  );
  const fields = useQuery({
    queryKey: ["fields", invoiceId, status],
    queryFn: () => readFields(invoiceId),
    refetchInterval: waiting ? 2000 : false,
  });
  const [message, setMessage] = useState("");
  const [saved, setSaved] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [editing, setEditing] = useState(false);
  useEffect(() => {
    if (!fields.data?.reused_file || processing.data?.reused_file) {
      return;
    }
    void queryClient.invalidateQueries({ queryKey: ["processing", invoiceId] });
  }, [fields.data?.reused_file, invoiceId, processing.data?.reused_file, queryClient]);
  const version = invoice.data?.version ?? 1;
  const back =
    account.role === "admin"
      ? status === "PENDING_APPROVAL"
        ? "/admin/invoices?show=pending"
        : status === "APPROVED"
          ? "/admin/invoices?show=approved"
          : "/admin/invoices"
      : status === "APPROVED"
        ? "/clerk/invoices"
        : "/clerk";
  async function run(action: () => Promise<unknown>): Promise<void> {
    try {
      await action();
      setSaved(true);
      setMessage("Saved.");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] }),
        queryClient.invalidateQueries({ queryKey: ["processing", invoiceId] }),
        queryClient.invalidateQueries({ queryKey: ["findings", invoiceId] }),
        queryClient.invalidateQueries({ queryKey: ["fields", invoiceId] }),
        queryClient.invalidateQueries({ queryKey: ["invoices"] }),
        queryClient.invalidateQueries({ queryKey: ["history", invoiceId] }),
      ]);
    } catch (caught) {
      setSaved(false);
      setMessage(caught instanceof Error ? caught.message : "The action failed.");
    }
  }
  const fieldValue = (name: string): string | null =>
    fields.data?.items.find((item) => item.name === name)?.value ?? null;
  const number =
    processing.data?.invoice_number_raw || invoice.data?.original_filename || "Invoice";
  const failed =
    status === "PROCESSING_FAILED"
      ? (readFailure(processing.data?.error_code) ?? "The document could not be read.")
      : null;
  return (
    <>
      {invoice.isPending ? <p className="ledger-empty">Loading the invoice.</p> : null}
      {invoice.isError ? <p className="ledger-alert">That invoice was not found.</p> : null}
      {invoice.data ? (
        <ReviewWorkspace
          invoiceId={invoiceId}
          back={back}
          number={number}
          supplierName={fieldValue("supplier_name_reviewed") ?? ""}
          invoiceDate={fieldValue("invoice_date_raw") ?? ""}
          currency={fieldValue("currency") ?? processing.data?.currency ?? null}
          grandTotal={fieldValue("grand_total") ?? processing.data?.grand_total ?? null}
          taxTotal={fieldValue("tax_total")}
          lineCount={fields.data?.line_summary?.count ?? fields.data?.lines.length ?? null}
          status={status}
          checksClear={checksClear}
          editable={Boolean(fields.data?.editable)}
          canDelete={Boolean(invoice.data && status && status !== "APPROVED")}
          waiting={waiting}
          documentError={documentError?.message ?? failed}
          fields={fields.data?.items ?? []}
          lines={fields.data?.lines ?? []}
          summary={fields.data?.line_summary ?? null}
          findings={openFindings}
          grandTotalApproved={Boolean(fields.data?.grand_total_approved)}
          supplierApproval={fields.data?.supplier_approval ?? null}
          duplicateOpen={duplicateOpen}
          editing={editing}
          editor={
            fields.data?.ready ? (
              <FieldList
                items={fields.data.items}
                editable={fields.data.editable}
                invoiceId={invoiceId}
                version={version}
                onRun={run}
                onRecheck={() => {
                  void queryClient.invalidateQueries({ queryKey: ["fields", invoiceId] });
                  void queryClient.invalidateQueries({ queryKey: ["findings", invoiceId] });
                  void queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] });
                }}
                demonstration={Boolean(processing.data?.demonstration_data)}
                reused={Boolean(fields.data.reused_file || processing.data?.reused_file)}
                waiting={waiting}
                initialEditing
                embedded
                taxTotalApproved={Boolean(fields.data.tax_total_approved)}
                grandTotalApproved={Boolean(fields.data.grand_total_approved)}
                supplierGstinApproved={Boolean(fields.data.supplier_gstin_approved)}
                customerGstinApproved={Boolean(fields.data.customer_gstin_approved)}
                onFinished={() => setEditing(false)}
              />
            ) : null
          }
          message={message}
          saved={saved}
          mimeType={invoice.data.mime_type}
          pageCount={invoice.data.page_count}
          version={version}
          allowReread={status === "PROCESSING_FAILED" && Boolean(processing.data?.retryable)}
          onRun={run}
          onStartEdit={() => setEditing(true)}
          onCancelEdit={() => setEditing(false)}
          onCheck={() => {
            void queryClient.invalidateQueries({ queryKey: ["fields", invoiceId] });
            void queryClient.invalidateQueries({ queryKey: ["findings", invoiceId] });
            void queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] });
          }}
          onSubmit={() => void run(() => submitInvoice(invoiceId, version))}
          onDelete={() => setConfirmDelete(true)}
          onCompare={() => setCompareOpen(true)}
          decision={
            account.role === "admin" &&
            account.id !== invoice.data.uploaded_by &&
            status === "PENDING_APPROVAL" ? (
              <DecisionActions
                invoiceId={invoiceId}
                version={version}
                onRun={run}
                duplicateOpen={duplicateOpen}
              />
            ) : null
          }
        />
      ) : null}
      {confirmDelete ? (
        <DeleteInvoiceDialog
          busy={removing}
          onClose={() => setConfirmDelete(false)}
          onConfirm={() => {
            setRemoving(true);
            void deleteInvoice(invoiceId)
              .then(async () => {
                await queryClient.invalidateQueries({ queryKey: ["invoices"] });
                navigate(back);
              })
              .catch((caught: unknown) => {
                setSaved(false);
                setMessage(
                  caught instanceof Error ? caught.message : "The invoice was not deleted.",
                );
                setConfirmDelete(false);
              })
              .finally(() => setRemoving(false));
          }}
        />
      ) : null}
      {compareOpen ? (
        <CompareDialog
          invoiceId={invoiceId}
          version={version}
          title={
            processing.data?.invoice_number_raw || invoice.data?.original_filename || "Invoice"
          }
          onClose={() => setCompareOpen(false)}
          onProceeded={async () => {
            await Promise.all([
              queryClient.invalidateQueries({ queryKey: ["findings", invoiceId] }),
              queryClient.invalidateQueries({ queryKey: ["duplicates", invoiceId] }),
              queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] }),
            ]);
          }}
        />
      ) : null}
      {logOpen ? (
        <InvoiceLog
          invoiceId={invoiceId}
          title={
            processing.data?.invoice_number_raw || invoice.data?.original_filename || "Invoice"
          }
          detailed={account.role === "admin"}
          onClose={() => setLogOpen(false)}
        />
      ) : null}
    </>
  );
}

const CHOICES: Record<string, { value: string; label: string }[]> = {
  invoice_type: [
    { value: "tax_invoice", label: "Tax invoice" },
    { value: "bill_of_supply", label: "Bill of supply" },
    { value: "non_gst", label: "Non-GST invoice" },
    { value: "proforma", label: "Proforma invoice" },
  ],
  reverse_charge: [
    { value: "yes", label: "Yes" },
    { value: "no", label: "No" },
  ],
  payment_status: [
    { value: "paid", label: "Paid" },
    { value: "partial", label: "Partially paid" },
    { value: "unpaid", label: "Unpaid" },
    { value: "unknown", label: "Unknown" },
  ],
  payment_method: [
    { value: "cash", label: "Cash" },
    { value: "bank_transfer", label: "Bank transfer" },
    { value: "upi", label: "UPI" },
    { value: "cheque", label: "Cheque" },
    { value: "card", label: "Card" },
    { value: "unknown", label: "Unknown" },
  ],
};

const STATES = [
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chhattisgarh",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
  "Andaman and Nicobar Islands",
  "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Jammu and Kashmir",
  "Ladakh",
  "Lakshadweep",
  "Puducherry",
];

const CURRENCIES = ["INR", "GBP", "EUR", "USD"];
const UNITS = ["NOS", "PCS", "HRS", "DAYS", "KGS", "LTR", "MTR", "BOX", "SET"];
const GST_RATES = ["0", "5", "12", "18", "28"];
const LEAVE_BLANK = "__leave_blank__";
const NOT_MANDATORY_FIELDS = new Set([
  "customer_gstin",
  "customer_billing_address",
  "customer_shipping_address",
  "customer_state",
]);
const UNREGISTERED = "__unregistered__";
const NOT_APPLICABLE = "__not_applicable__";
const NO_DISCOUNT = "__no_discount__";
const CALCULATE = "__calculate__";
const FROM_TERMS = "__from_payment_terms__";
const GENERATE = "__generate__";
const CONFIRM_DATE = "__confirm_date__";

const ABSENCE_TEXT: Record<string, string> = {
  left_blank: "Left blank",
  not_applicable: "Not applicable",
  unregistered: "Unregistered",
};

function DeleteInvoiceDialog({
  busy,
  onClose,
  onConfirm,
}: {
  busy: boolean;
  onClose: () => void;
  onConfirm: () => void;
}): ReactElement {
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <div
        className="ledger-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-invoice-title"
      >
        <h2 id="delete-invoice-title">Delete this invoice?</h2>
        <p className="ledger-note">The document and the extracted fields will be removed.</p>
        <div className="ledger-actions">
          <button className="ledger-button-quiet" type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            className="ledger-button-danger"
            type="button"
            onClick={onConfirm}
            disabled={busy}
          >
            Delete invoice
          </button>
        </div>
      </div>
    </>
  );
}

/**
 * An open order stays available to the invoice that already stores it.
 *
 */
function selectableOrders(orders: PurchaseOrder[], invoiceId: string): PurchaseOrder[] {
  return orders.filter(
    (order) =>
      order.status === "open" &&
      (!order.used_by_invoice_id || order.used_by_invoice_id === invoiceId),
  );
}

function FieldList({
  items,
  editable,
  invoiceId,
  version,
  onRun,
  onRecheck,
  demonstration,
  reused,
  waiting,
  initialEditing = false,
  embedded = false,
  taxTotalApproved = false,
  grandTotalApproved = false,
  supplierGstinApproved = false,
  customerGstinApproved = false,
  onFinished,
}: {
  items: ReviewField[];
  editable: boolean;
  invoiceId: string;
  version: number;
  onRun: (action: () => Promise<unknown>) => Promise<void>;
  onRecheck: () => void;
  demonstration: boolean;
  reused: boolean;
  waiting: boolean;
  initialEditing?: boolean;
  embedded?: boolean;
  taxTotalApproved?: boolean;
  grandTotalApproved?: boolean;
  supplierGstinApproved?: boolean;
  customerGstinApproved?: boolean;
  onFinished?: () => void;
}): ReactElement {
  const [editing, setEditing] = useState(initialEditing);
  const [draft, setDraft] = useState<Record<string, string>>(() =>
    initialEditing ? Object.fromEntries(items.map((item) => [item.name, reviewedText(item)])) : {},
  );
  const [supplierId, setSupplierId] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [asking, setAsking] = useState(false);
  const [notice, setNotice] = useState("");
  const [confirmedDate, setConfirmedDate] = useState<string | null>(null);
  const [approvedTax, setApprovedTax] = useState<string | null>(() =>
    initialEditing && taxTotalApproved
      ? (items.find((item) => item.name === "tax_total")?.value ?? "").trim()
      : null,
  );
  const [approvedGrand, setApprovedGrand] = useState<string | null>(() =>
    initialEditing && grandTotalApproved
      ? (items.find((item) => item.name === "grand_total")?.value ?? "").trim()
      : null,
  );
  const [grandTouched, setGrandTouched] = useState(false);
  const [approvedGstin, setApprovedGstin] = useState<Record<string, string | null>>(() => ({
    supplier_tax_number_reviewed:
      initialEditing && supplierGstinApproved
        ? (items.find((item) => item.name === "supplier_tax_number_reviewed")?.value ?? "").trim()
        : null,
    customer_gstin:
      initialEditing && customerGstinApproved
        ? (items.find((item) => item.name === "customer_gstin")?.value ?? "").trim()
        : null,
  }));
  const [taxTouched, setTaxTouched] = useState(false);
  const [taxAwaiting, setTaxAwaiting] = useState(false);
  const confirmDate =
    confirmedDate !== null && confirmedDate === (draft.invoice_date_raw ?? "").trim();
  const suppliers = useQuery({
    queryKey: ["active-suppliers"],
    queryFn: listActiveSuppliers,
    enabled: editing,
  });
  const customers = useQuery({
    queryKey: ["active-customers"],
    queryFn: listActiveCustomers,
    enabled: editing,
  });
  const orders = useQuery({
    queryKey: ["purchase-orders"],
    queryFn: listPurchaseOrders,
    enabled: editing,
  });
  const queryClient = useQueryClient();
  const [creatingOrder, setCreatingOrder] = useState(false);
  function beginEdit(): void {
    const next: Record<string, string> = {};
    for (const item of items) {
      next[item.name] = reviewedText(item);
    }
    setDraft(next);
    setNotice("");
    setConfirmedDate(null);
    setApprovedTax(taxTotalApproved ? (next.tax_total ?? "").trim() : null);
    setApprovedGrand(grandTotalApproved ? (next.grand_total ?? "").trim() : null);
    setGrandTouched(false);
    setTaxTouched(false);
    setTaxAwaiting(false);
    setEditing(true);
  }
  function setField(name: string, value: string): void {
    setDraft((current) => ({ ...current, [name]: value }));
    if (name === "invoice_date_raw" && value.trim() !== confirmedDate) {
      setConfirmedDate(null);
    }
    if (
      name === "tax_total" ||
      name === "cgst_amount" ||
      name === "sgst_amount" ||
      name === "igst_amount"
    ) {
      setApprovedTax(null);
      setTaxTouched(true);
      setTaxAwaiting(false);
    }
    if (
      name === "grand_total" ||
      name === "subtotal" ||
      name === "discount_amount" ||
      name === "additional_charges" ||
      name === "tax_total"
    ) {
      setApprovedGrand(null);
      setGrandTouched(true);
    }
    if (isGstinField(name)) {
      setApprovedGstin((current) =>
        current[name] === value.trim() ? current : { ...current, [name]: null },
      );
    }
  }
  function approveGstin(name: string): void {
    setApprovedGstin((current) => ({ ...current, [name]: (draft[name] ?? "").trim() }));
  }
  function approveTaxTotal(): void {
    const amount = (draft.tax_total ?? "").trim();
    if (moneyCents(amount) === null) {
      return;
    }
    setApprovedTax(amount);
    setTaxTouched(true);
    setTaxAwaiting(false);
  }
  function approveGrandTotal(): void {
    const amount = (draft.grand_total ?? "").trim();
    if (moneyCents(amount) === null) {
      return;
    }
    setApprovedGrand(amount);
    setGrandTouched(true);
  }
  function confirmInvoiceDate(): void {
    const value = (draft.invoice_date_raw ?? "").trim();
    if (value) {
      setConfirmedDate(value);
    }
  }
  function markDueOptional(): void {
    setField("due_date", LEAVE_BLANK);
  }
  function applySupplier(id: string): void {
    setSupplierId(id);
    const supplier = suppliers.data?.items.find((item) => item.id === id);
    if (!supplier) {
      return;
    }
    const tax = supplier.tax_registration_number ?? "";
    setDraft((current) => ({
      ...current,
      supplier_name_reviewed: supplier.registered_name,
      supplier_tax_number_reviewed: tax,
      supplier_address: supplier.address,
      supplier_state: supplier.state,
      supplier_phone: supplier.phone,
      supplier_email: supplier.email,
    }));
    setApprovedGstin((current) =>
      current.supplier_tax_number_reviewed === tax.trim()
        ? current
        : { ...current, supplier_tax_number_reviewed: null },
    );
  }
  function applyCustomer(id: string): void {
    setCustomerId(id);
    const customer = customers.data?.items.find((item) => item.id === id);
    if (!customer) {
      return;
    }
    setDraft((current) => ({
      ...current,
      ...copied(current, {
        customer_name: customer.registered_name,
        customer_gstin: customer.tax_registration_number ?? "",
        customer_billing_address: customer.billing_address,
        customer_shipping_address: customer.shipping_address,
        customer_state: customer.state,
      }),
    }));
  }
  function onSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!editing) {
      return;
    }
    const data = new FormData(event.currentTarget);
    const fields: Record<string, string> = {};
    for (const item of items) {
      if (!item.correctable) {
        continue;
      }
      const next = draft[item.name] ?? "";
      const changed = next.trim() !== reviewedText(item).trim();
      const confirm =
        item.badge === "needs_verification" && next.trim() !== "" && (item.value ?? "") !== "";
      if (changed || confirm) {
        fields[item.name] = next;
      }
    }
    if (confirmDate) {
      const printed = draft.invoice_date_raw ?? "";
      if (printed && !printed.startsWith("__")) {
        fields.invoice_date_raw = printed;
      }
      fields.invoice_date_confirmed = "true";
    }
    const tax = (draft.tax_total ?? "").trim();
    if (approvedTax !== null && moneyCents(approvedTax) === moneyCents(tax)) {
      fields.tax_total_approved = "true";
    } else if (taxTouched && taxTotalApproved) {
      fields.tax_total_approved = "false";
    }
    const grand = (draft.grand_total ?? "").trim();
    if (approvedGrand !== null && moneyCents(approvedGrand) === moneyCents(grand)) {
      fields.grand_total_approved = "true";
    } else if (grandTouched && grandTotalApproved) {
      fields.grand_total_approved = "false";
    }
    rememberGstin(
      fields,
      "supplier_tax_number_reviewed",
      "supplier_gstin_approved",
      draft,
      approvedGstin,
      supplierGstinApproved,
    );
    rememberGstin(
      fields,
      "customer_gstin",
      "customer_gstin_approved",
      draft,
      approvedGstin,
      customerGstinApproved,
    );
    if (Object.keys(fields).length === 0) {
      setEditing(false);
      onFinished?.();
      return;
    }
    void onRun(async () => {
      await correctInvoice(invoiceId, version, String(data.get("reason") ?? ""), fields);
      setEditing(false);
      onFinished?.();
    });
  }
  return (
    <>
      {embedded ? null : (
        <div className="ledger-panel-head">
          <h2>Extracted fields</h2>
          {editable ? (
            <div className="ledger-panel-actions">
              <button className="ledger-button-quiet" type="button" onClick={onRecheck}>
                Check again
              </button>
              <button
                className="ledger-button-quiet"
                type="button"
                onClick={() => {
                  if (editing) {
                    setEditing(false);
                    onFinished?.();
                  } else {
                    beginEdit();
                  }
                }}
              >
                {editing ? "Cancel" : "Edit"}
              </button>
              <button
                className="ledger-button"
                type="submit"
                form="invoice-fields"
                disabled={!editing}
              >
                Save
              </button>
            </div>
          ) : null}
        </div>
      )}
      {reused ? (
        <p className="ledger-note">
          These fields were copied from an earlier upload of the same file.
        </p>
      ) : null}
      {demonstration ? (
        <p className="ledger-note">
          Demonstration data. This extraction did not come from a model.
        </p>
      ) : null}
      {waiting ? (
        <p className="ledger-note">Extraction is queued. This page checks again automatically.</p>
      ) : null}
      {notice ? <p className="ledger-note">{notice}</p> : null}
      <form id="invoice-fields" onSubmit={onSubmit}>
        {embedded && editing ? (
          <EditGroups
            items={items}
            draft={draft}
            confirmDate={confirmDate}
            approvedTax={approvedTax}
            approvedGrand={approvedGrand}
            taxAwaiting={taxAwaiting}
            onField={setField}
            onConfirmDate={confirmInvoiceDate}
            onApproveTax={approveTaxTotal}
            onApproveGrand={approveGrandTotal}
            onDueOptional={markDueOptional}
            suppliers={suppliers.data?.items ?? []}
            customers={customers.data?.items ?? []}
            orders={selectableOrders(orders.data?.items ?? [], invoiceId)}
            supplierId={supplierId}
            customerId={customerId}
            onSupplier={applySupplier}
            onCustomer={applyCustomer}
            onAsk={() => setAsking(true)}
            onCreateOrder={() => setCreatingOrder(true)}
            onNotice={setNotice}
            approvedGstin={approvedGstin}
            onApproveGstin={approveGstin}
          />
        ) : (
          <div className="ledger-facts-row">
            {items.map((item) => (
              <article className="ledger-fact" key={item.name}>
                <FieldMark badge={item.badge} reasons={item.reasons} />
                <div>
                  <span className="ledger-meta">{item.label}</span>
                  {editing && item.correctable ? (
                    <FieldEditor
                      item={item}
                      value={draft[item.name] ?? ""}
                      onChange={(value) => setField(item.name, value)}
                      suppliers={suppliers.data?.items ?? []}
                      customers={customers.data?.items ?? []}
                      orders={selectableOrders(orders.data?.items ?? [], invoiceId)}
                      supplierId={supplierId}
                      customerId={customerId}
                      customerName={draft.customer_name ?? ""}
                      onSupplier={applySupplier}
                      onCustomer={applyCustomer}
                      onAsk={() => setAsking(true)}
                      onCreateOrder={() => setCreatingOrder(true)}
                      onNotice={setNotice}
                      confirmDate={item.name === "invoice_date_raw" && confirmDate}
                      onConfirmDate={confirmInvoiceDate}
                    />
                  ) : (
                    <strong>{shownValue(item)}</strong>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
        {editing && !embedded ? (
          <label className="ledger-field ledger-fact-reason">
            Reason
            <input className="ledger-input" name="reason" required />
          </label>
        ) : null}
      </form>
      {asking ? (
        <SupplierRequestDialog
          onClose={() => setAsking(false)}
          onSaved={(text) => {
            setAsking(false);
            setNotice(text);
          }}
        />
      ) : null}
      {creatingOrder ? (
        <PurchaseOrderDialog
          suppliers={orders.data?.suppliers ?? []}
          supplierName={draft.supplier_name_reviewed ?? ""}
          currency={draft.currency ?? ""}
          onClose={() => setCreatingOrder(false)}
          onCreated={async (reference) => {
            await queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
            setField("po_reference_raw", reference);
            setCreatingOrder(false);
          }}
        />
      ) : null}
    </>
  );
}

function copied(
  current: Record<string, string>,
  values: Record<string, string>,
): Record<string, string> {
  const next: Record<string, string> = {};
  for (const [name, value] of Object.entries(values)) {
    if (value.trim()) {
      next[name] = value;
    }
  }
  return { ...current, ...next };
}

/**
 * Edit form in the same three cards as the view. A settled field gets a green
 * border and stays in its card. Save stays on this form, and still asks for a
 * reason.
 */
function EditGroups({
  items,
  draft,
  confirmDate,
  approvedTax,
  approvedGrand,
  taxAwaiting,
  onField,
  onConfirmDate,
  onApproveTax,
  onApproveGrand,
  onDueOptional,
  suppliers,
  customers,
  orders,
  supplierId,
  customerId,
  onSupplier,
  onCustomer,
  onAsk,
  onCreateOrder,
  onNotice,
  approvedGstin,
  onApproveGstin,
}: {
  items: ReviewField[];
  draft: Record<string, string>;
  confirmDate: boolean;
  approvedTax: string | null;
  approvedGrand: string | null;
  taxAwaiting: boolean;
  onField: (name: string, value: string) => void;
  onConfirmDate: () => void;
  onApproveTax: () => void;
  onApproveGrand: () => void;
  onDueOptional: () => void;
  suppliers: ActiveSupplier[];
  customers: Customer[];
  orders: { po_reference: string }[];
  supplierId: string;
  customerId: string;
  onSupplier: (id: string) => void;
  onCustomer: (id: string) => void;
  onAsk: () => void;
  onCreateOrder: () => void;
  onNotice: (text: string) => void;
  approvedGstin: Record<string, string | null>;
  onApproveGstin: (name: string) => void;
}): ReactElement {
  const byName = new Map(items.map((item) => [item.name, item]));
  const used = new Set(EDIT_GROUPS.flatMap((group) => group.names));
  const rest = items.filter((item) => !used.has(item.name));
  return (
    <>
      <div className="review-edit-title">
        <h2>Edit invoice details</h2>
        <div className="review-edit-actions">
          <span>* Required field</span>
          <button className="review-button review-button-primary" type="submit">
            Save
          </button>
        </div>
      </div>
      <div className="review-sections">
        {EDIT_GROUPS.map((group) => (
          <EditCard
            key={group.title}
            title={group.title}
            wide={group.wide}
            names={group.names}
            byName={byName}
            draft={draft}
            confirmDate={confirmDate}
            approvedTax={approvedTax}
            approvedGrand={approvedGrand}
            taxAwaiting={taxAwaiting}
            onField={onField}
            onConfirmDate={onConfirmDate}
            onApproveTax={onApproveTax}
            onApproveGrand={onApproveGrand}
            onDueOptional={onDueOptional}
            suppliers={suppliers}
            customers={customers}
            orders={orders}
            supplierId={supplierId}
            customerId={customerId}
            onSupplier={onSupplier}
            onCustomer={onCustomer}
            onAsk={onAsk}
            onCreateOrder={onCreateOrder}
            onNotice={onNotice}
            approvedGstin={approvedGstin}
            onApproveGstin={onApproveGstin}
          />
        ))}
        {rest.length > 0 ? (
          <EditCard
            title="Other details"
            wide
            names={rest.map((item) => item.name)}
            byName={byName}
            draft={draft}
            confirmDate={confirmDate}
            approvedTax={approvedTax}
            approvedGrand={approvedGrand}
            taxAwaiting={taxAwaiting}
            onField={onField}
            onConfirmDate={onConfirmDate}
            onApproveTax={onApproveTax}
            onApproveGrand={onApproveGrand}
            onDueOptional={onDueOptional}
            suppliers={suppliers}
            customers={customers}
            orders={orders}
            supplierId={supplierId}
            customerId={customerId}
            onSupplier={onSupplier}
            onCustomer={onCustomer}
            onAsk={onAsk}
            onCreateOrder={onCreateOrder}
            onNotice={onNotice}
            approvedGstin={approvedGstin}
            onApproveGstin={onApproveGstin}
          />
        ) : null}
      </div>
      <div className="review-edit-save">
        <label className="ledger-field review-edit-reason">
          Reason
          <input className="ledger-input" name="reason" required />
        </label>
        <button className="review-button review-button-primary" type="submit">
          Save
        </button>
      </div>
    </>
  );
}

const EDIT_GROUPS: { title: string; names: string[]; wide?: boolean }[] = [
  {
    title: "Invoice information",
    names: [
      "invoice_number_raw",
      "invoice_date_raw",
      "invoice_type",
      "due_date",
      "place_of_supply",
      "currency",
    ],
  },
  {
    title: "Supplier details",
    names: [
      "supplier_name_reviewed",
      "supplier_tax_number_reviewed",
      "supplier_address",
      "supplier_state",
    ],
  },
  {
    title: "Buyer details",
    wide: true,
    names: ["customer_name", "customer_gstin", "customer_billing_address", "customer_state"],
  },
  {
    title: "Amounts",
    wide: true,
    names: ["cgst_amount", "sgst_amount", "igst_amount", "tax_total", "subtotal", "grand_total"],
  },
];

const KEY_FIELDS = new Set([
  "invoice_number_raw",
  "invoice_date_raw",
  "supplier_name_reviewed",
  "customer_name",
]);

function EditCard({
  title,
  wide = false,
  names,
  byName,
  draft,
  confirmDate,
  approvedTax,
  approvedGrand,
  taxAwaiting,
  onField,
  onConfirmDate,
  onApproveTax,
  onApproveGrand,
  onDueOptional,
  suppliers,
  customers,
  orders,
  supplierId,
  customerId,
  onSupplier,
  onCustomer,
  onAsk,
  onCreateOrder,
  onNotice,
  approvedGstin,
  onApproveGstin,
}: {
  title: string;
  wide?: boolean;
  names: string[];
  byName: Map<string, ReviewField>;
  draft: Record<string, string>;
  confirmDate: boolean;
  approvedTax: string | null;
  approvedGrand: string | null;
  taxAwaiting: boolean;
  onField: (name: string, value: string) => void;
  onConfirmDate: () => void;
  onApproveTax: () => void;
  onApproveGrand: () => void;
  onDueOptional: () => void;
  suppliers: ActiveSupplier[];
  customers: Customer[];
  orders: { po_reference: string }[];
  supplierId: string;
  customerId: string;
  onSupplier: (id: string) => void;
  onCustomer: (id: string) => void;
  onAsk: () => void;
  onCreateOrder: () => void;
  onNotice: (text: string) => void;
  approvedGstin: Record<string, string | null>;
  onApproveGstin: (name: string) => void;
}): ReactElement {
  const rows = names
    .map((name) => byName.get(name))
    .filter((item): item is ReviewField => Boolean(item));
  if (rows.length === 0) {
    return <></>;
  }
  return (
    <section className={wide ? "review-section review-section-wide" : "review-section"}>
      <h2>{title}</h2>
      <div className="review-form-grid">
        {rows.map((item) => {
          const tax =
            item.name === "tax_total" ? taxFieldState(draft, approvedTax, taxAwaiting) : null;
          const grand = item.name === "grand_total" ? grandFieldState(draft, approvedGrand) : null;
          const gstin = gstinTone(
            item.name,
            draft[item.name] ?? "",
            approvedGstin[item.name] ?? null,
          );
          const ready = gstin
            ? gstin === "ready"
            : tax
              ? tax.tone === "ready"
              : grand
                ? grand.tone === "ready"
                : settled(item, draft, confirmDate);
          const wrong = tax?.tone === "wrong" || grand?.tone === "wrong" || gstin === "bad";
          return (
            <div className="review-edit-field" key={item.name}>
              <span className="review-label">
                {item.label}
                {KEY_FIELDS.has(item.name) ? " *" : ""}
              </span>
              <span className="review-control-row">
                <span
                  className={
                    wrong
                      ? "review-control is-wrong"
                      : ready
                        ? "review-control is-ready"
                        : "review-control"
                  }
                >
                  {item.correctable ? (
                    <FieldEditor
                      item={item}
                      value={draft[item.name] ?? ""}
                      onChange={(value) => onField(item.name, value)}
                      suppliers={suppliers}
                      customers={customers}
                      orders={orders}
                      supplierId={supplierId}
                      customerId={customerId}
                      customerName={draft.customer_name ?? ""}
                      onSupplier={onSupplier}
                      onCustomer={onCustomer}
                      onAsk={onAsk}
                      onCreateOrder={onCreateOrder}
                      onNotice={onNotice}
                      confirmDate={item.name === "invoice_date_raw" && confirmDate}
                      onConfirmDate={onConfirmDate}
                      quiet={ready}
                    />
                  ) : (
                    <strong>{shownValue(item)}</strong>
                  )}
                </span>
                {item.name === "invoice_date_raw" ? (
                  <button
                    className="review-button"
                    type="button"
                    disabled={confirmDate}
                    onClick={onConfirmDate}
                  >
                    Confirm date
                  </button>
                ) : null}
                {item.name === "due_date" ? (
                  <button
                    className="review-button"
                    type="button"
                    disabled={(draft.due_date ?? "").trim() === LEAVE_BLANK}
                    onClick={onDueOptional}
                  >
                    Not mandatory
                  </button>
                ) : null}
                {NOT_MANDATORY_FIELDS.has(item.name) &&
                ((draft[item.name] ?? "").trim() === "" ||
                  (draft[item.name] ?? "").trim() === LEAVE_BLANK) ? (
                  <button
                    className="review-button"
                    type="button"
                    disabled={(draft[item.name] ?? "").trim() === LEAVE_BLANK}
                    onClick={() => onField(item.name, LEAVE_BLANK)}
                  >
                    Not mandatory
                  </button>
                ) : null}
                {tax?.tone === "wrong" ? (
                  <button className="review-button" type="button" onClick={onApproveTax}>
                    Approve new amount
                  </button>
                ) : null}
                {grand?.tone === "wrong" && moneyCents(draft.grand_total ?? "") !== null ? (
                  <button className="review-button" type="button" onClick={onApproveGrand}>
                    Approve new amount
                  </button>
                ) : null}
                {gstin === "bad" ? (
                  <>
                    <em className="review-status review-status-bad">{gstinMessage(item.name)}</em>
                    <button
                      className="review-button"
                      type="button"
                      onClick={() => onApproveGstin(item.name)}
                    >
                      Approve anyway
                    </button>
                  </>
                ) : null}
              </span>
              {tax?.tone === "wrong" ? (
                <p className="review-status review-status-bad">
                  {`The amount should be ${tax.sum}, but it is showing ${(draft.tax_total ?? "").trim()}.`}
                </p>
              ) : null}
              {grand?.tone === "wrong" ? (
                <p className="review-status review-status-bad">
                  The amount should be {grand.sum}, but it is showing{" "}
                  {grand.shown || "a blank amount"}.
                </p>
              ) : null}
            </div>
          );
        })}
      </div>
    </section>
  );
}

const GSTIN_SHAPE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

function gstinShape(value: string): boolean {
  return GSTIN_SHAPE.test(value.replace(/ /g, "").toUpperCase());
}

function gstinMessage(name: string): string {
  return name === "customer_gstin"
    ? "The customer GSTIN is not a 15-character GSTIN."
    : "The supplier GSTIN is not a 15-character GSTIN.";
}

function gstinTone(name: string, value: string, approved: string | null): "ready" | "bad" | null {
  if (!isGstinField(name)) {
    return null;
  }
  const text = value.trim();
  if (!text || text.startsWith("__")) {
    return null;
  }
  if (gstinShape(text)) {
    return null;
  }
  return approved === text ? "ready" : "bad";
}

function rememberGstin(
  fields: Record<string, string>,
  name: string,
  flag: string,
  draft: Record<string, string>,
  approved: Record<string, string | null>,
  stored: boolean,
): void {
  const value = (draft[name] ?? "").trim();
  const accepted = approved[name] === value && !gstinShape(value);
  if (accepted && !stored) {
    fields[flag] = "true";
  } else if (stored && !accepted) {
    fields[flag] = "false";
  }
}

function settled(item: ReviewField, draft: Record<string, string>, confirmDate: boolean): boolean {
  const current = (draft[item.name] ?? "").trim();
  const original = (item.value ?? "").trim();
  if (item.name === "invoice_date_raw") {
    if (confirmDate) {
      return true;
    }
    return current === original && item.badge === "verified";
  }
  if (
    (item.name === "due_date" || NOT_MANDATORY_FIELDS.has(item.name)) &&
    (current === LEAVE_BLANK || current === NOT_APPLICABLE)
  ) {
    return true;
  }
  if (current !== original) {
    return true;
  }
  return item.badge === "verified";
}

/** Green tick for a checked field, yellow dot while it still needs a look. */
function FieldMark({ badge, reasons }: { badge: string; reasons: string[] }): ReactElement {
  if (badge === "verified") {
    return (
      <svg className="ledger-tick" viewBox="0 0 16 16" aria-label="Verified">
        <circle cx="8" cy="8" r="7" />
        <path d="M4.5 8.2 7 10.6 11.5 5.6" />
      </svg>
    );
  }
  const text = reasons.join(" ");
  return (
    <span className="ledger-mark">
      <span className="ledger-dot" tabIndex={0} aria-label={text || "Needs verification"} />
      {reasons.length > 0 ? (
        <span className="ledger-reason" role="tooltip">
          {reasons.map((reason) => (
            <span key={reason}>{reason}</span>
          ))}
        </span>
      ) : null}
    </span>
  );
}

function reviewedText(item: ReviewField): string {
  if (
    item.absence === "left_blank" &&
    (item.name === "due_date" || NOT_MANDATORY_FIELDS.has(item.name))
  ) {
    return LEAVE_BLANK;
  }
  return item.value ?? "";
}

function customerDetail(customer: Customer, name: string): string {
  if (name === "customer_gstin") {
    return customer.tax_registration_number ?? "";
  }
  if (name === "customer_billing_address") {
    return customer.billing_address;
  }
  if (name === "customer_shipping_address") {
    return customer.shipping_address;
  }
  if (name === "customer_state") {
    return customer.state;
  }
  return customer.registered_name;
}

function shownValue(item: ReviewField): string {
  if (item.absence && ABSENCE_TEXT[item.absence]) {
    return ABSENCE_TEXT[item.absence];
  }
  if (!item.value) {
    return "Not extracted";
  }
  const choice = CHOICES[item.name]?.find((option) => option.value === item.value);
  return choice ? choice.label : item.value;
}

function FieldEditor({
  item,
  value,
  onChange,
  suppliers,
  customers,
  orders,
  supplierId,
  customerId,
  customerName,
  onSupplier,
  onCustomer,
  onAsk,
  onCreateOrder,
  onNotice,
  confirmDate = false,
  onConfirmDate,
  quiet = false,
}: {
  item: ReviewField;
  value: string;
  onChange: (value: string) => void;
  suppliers: ActiveSupplier[];
  customers: Customer[];
  orders: { po_reference: string }[];
  supplierId: string;
  customerId: string;
  customerName: string;
  onSupplier: (id: string) => void;
  onCustomer: (id: string) => void;
  onAsk: () => void;
  onCreateOrder: () => void;
  onNotice: (text: string) => void;
  confirmDate?: boolean;
  onConfirmDate?: () => void;
  quiet?: boolean;
}): ReactElement {
  const suffix = lineSuffix(item.name);
  const actions = fieldActions(item.name, suffix);
  function matchedCustomerId(): string {
    const chosen = customers.find((customer) => customer.id === customerId);
    if (chosen) {
      return chosen.id;
    }
    const name = customerName.trim().toLowerCase();
    const matches = customers.filter(
      (customer) => customer.registered_name.trim().toLowerCase() === name,
    );
    if (matches.length === 1) {
      return matches[0].id;
    }
    onNotice(
      matches.length > 1
        ? "More than one customer has that name. Choose the customer from the list."
        : "That customer is not in the customer list.",
    );
    return "";
  }
  // The list stays after a choice, including when the field is green.
  if (item.name === "supplier_name_reviewed") {
    const matched =
      suppliers.find((supplier) => supplier.id === supplierId) ??
      suppliers.find(
        (supplier) => supplier.registered_name.trim().toLowerCase() === value.trim().toLowerCase(),
      );
    const selected = matched?.id ?? value;
    return (
      <>
        <select
          className="ledger-select"
          aria-label="Supplier"
          value={selected}
          onChange={(event) => {
            const next = event.target.value;
            if (suppliers.some((supplier) => supplier.id === next)) {
              onSupplier(next);
              return;
            }
            onChange(next);
          }}
        >
          <option value="">Select supplier</option>
          {value && !matched ? <option value={value}>{value}</option> : null}
          {suppliers.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.registered_name}
            </option>
          ))}
        </select>
        <button className="ledger-button-quiet" type="button" onClick={onAsk}>
          Request new supplier
        </button>
      </>
    );
  }
  if (item.name === "customer_name") {
    const matched =
      customers.find((customer) => customer.id === customerId) ??
      customers.find(
        (customer) => customer.registered_name.trim().toLowerCase() === value.trim().toLowerCase(),
      );
    const selected = matched?.id ?? value;
    return (
      <select
        className="ledger-select"
        aria-label="Customer name"
        value={selected}
        onChange={(event) => {
          const next = event.target.value;
          if (customers.some((customer) => customer.id === next)) {
            onCustomer(next);
            return;
          }
          onChange(next);
        }}
      >
        <option value="">Select customer</option>
        {value && !matched ? <option value={value}>{value}</option> : null}
        {customers.map((customer) => (
          <option key={customer.id} value={customer.id}>
            {customer.registered_name}
          </option>
        ))}
      </select>
    );
  }
  if (item.name === "po_reference_raw") {
    const selected = orders.some((order) => order.po_reference === value) ? value : "";
    return (
      <select
        className="ledger-select"
        aria-label="Select purchase order"
        value={selected}
        onChange={(event) => {
          const next = event.target.value;
          if (next === CREATE_PURCHASE_ORDER) {
            onCreateOrder();
            return;
          }
          onChange(next);
        }}
      >
        <option value="">Select purchase order</option>
        {orders.map((order) => (
          <option key={order.po_reference} value={order.po_reference}>
            {order.po_reference}
          </option>
        ))}
        <option value={CREATE_PURCHASE_ORDER}>Create purchase order</option>
      </select>
    );
  }
  return (
    <>
      <FieldControl
        item={item}
        value={value}
        onChange={onChange}
        actions={quiet ? [] : actions}
        onAction={(action) => {
          if (action === "use-supplier" && !supplierId) {
            onNotice("Choose a supplier first.");
            return;
          }
          if (action === "use-supplier") {
            onSupplier(supplierId);
            return;
          }
          if (action === "use-customer") {
            const id = matchedCustomerId();
            const customer = customers.find((entry) => entry.id === id);
            if (!id || !customer) {
              return;
            }
            onCustomer(id);
            const stored = customerDetail(customer, item.name);
            onNotice(stored.trim() ? "" : "That customer has nothing stored for this field.");
            return;
          }
          if (action === CONFIRM_DATE) {
            onConfirmDate?.();
            return;
          }
          onChange(action);
        }}
      />
      {!quiet && confirmDate ? (
        <p className="ledger-note">The printed day and month will be confirmed when you save.</p>
      ) : null}
    </>
  );
}

function FieldControl({
  item,
  value,
  onChange,
  actions,
  onAction,
}: {
  item: ReviewField;
  value: string;
  onChange: (value: string) => void;
  actions: { value: string; label: string }[];
  onAction: (action: string) => void;
}): ReactElement {
  const suffix = lineSuffix(item.name);
  const choices = CHOICES[item.name];
  function pick(next: string): void {
    if (next === CONFIRM_DATE || next === "use-supplier" || next === "use-customer") {
      onAction(next);
      return;
    }
    onChange(next);
  }
  if (choices) {
    return (
      <select
        className="ledger-select"
        value={value}
        onChange={(event) => pick(event.target.value)}
      >
        <option value="">Choose</option>
        {choices.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
        {actions.map((action) => (
          <option key={action.value} value={action.value}>
            {action.label}
          </option>
        ))}
      </select>
    );
  }
  if (
    item.name === "place_of_supply" ||
    item.name === "supplier_state" ||
    item.name === "customer_state"
  ) {
    return (
      <select
        className="ledger-select"
        value={value}
        onChange={(event) => pick(event.target.value)}
      >
        <option value="">Select state</option>
        {value === LEAVE_BLANK ? <option value={LEAVE_BLANK}>Not mandatory</option> : null}
        {withCurrent(STATES, value).map((state) => (
          <option key={state} value={state}>
            {state}
          </option>
        ))}
        {actions.map((action) => (
          <option key={action.value} value={action.value}>
            {action.label}
          </option>
        ))}
      </select>
    );
  }
  if (item.name === "currency") {
    return (
      <select
        className="ledger-select"
        value={value}
        onChange={(event) => pick(event.target.value)}
      >
        <option value="">Select currency</option>
        {withCurrent(CURRENCIES, value).map((currency) => (
          <option key={currency} value={currency}>
            {currency}
          </option>
        ))}
        {actions.map((action) => (
          <option key={action.value} value={action.value}>
            {action.label}
          </option>
        ))}
      </select>
    );
  }
  if (suffix === "unit") {
    return (
      <select
        className="ledger-select"
        value={value}
        onChange={(event) => pick(event.target.value)}
      >
        <option value="">Select unit</option>
        {withCurrent(UNITS, value).map((unit) => (
          <option key={unit} value={unit}>
            {unit}
          </option>
        ))}
        {actions.map((action) => (
          <option key={action.value} value={action.value}>
            {action.label}
          </option>
        ))}
      </select>
    );
  }
  if (suffix === "gst_rate") {
    return (
      <select
        className="ledger-select"
        value={value}
        onChange={(event) => pick(event.target.value)}
      >
        <option value="">Select GST rate</option>
        {withCurrent(GST_RATES, value).map((rate) => (
          <option key={rate} value={rate}>
            {rate}
          </option>
        ))}
        {actions.map((action) => (
          <option key={action.value} value={action.value}>
            {action.label}
          </option>
        ))}
      </select>
    );
  }
  const dateField = item.name === "invoice_date_raw" || item.name === "due_date";
  return (
    <SingleChoice
      date={dateField}
      value={value}
      actions={actions}
      blankText={NOT_MANDATORY_FIELDS.has(item.name) ? "Not mandatory" : undefined}
      onChange={onChange}
      onAction={onAction}
    />
  );
}

/** One box. A date, or a named choice such as Leave blank, is selected here. */
function SingleChoice({
  date,
  value,
  actions,
  blankText,
  onChange,
  onAction,
}: {
  date: boolean;
  value: string;
  actions: { value: string; label: string }[];
  blankText?: string;
  onChange: (value: string) => void;
  onAction: (action: string) => void;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const iso = /^\d{4}-\d{2}-\d{2}$/.test(value);
  useEffect(() => {
    if (!open) {
      return;
    }
    function close(event: MouseEvent): void {
      if (!root.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  if (actions.length === 0) {
    if (date && (calendarIso(value) !== null || value === LEAVE_BLANK)) {
      return (
        <DateField
          allowFuture
          value={value === LEAVE_BLANK ? "" : (calendarIso(value) ?? "")}
          onValue={onChange}
        />
      );
    }
    return (
      <input
        className="ledger-input"
        value={value.startsWith("__") ? "" : value}
        placeholder={shownToken(value, blankText)}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }
  const shown = value.startsWith("__")
    ? shownToken(value, blankText)
    : iso
      ? formatIso(value)
      : value || (date ? "Select date" : "");
  const token = value.startsWith("__");
  const parsed = date && !token ? calendarIso(value) : null;
  return (
    <div className={parsed !== null ? "review-single is-date" : "review-single"} ref={root}>
      {parsed !== null ? (
        <DateField allowFuture value={parsed} onValue={onChange} />
      ) : date ? (
        <button
          className="ledger-select review-single-button"
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
        >
          {shown || "Select date"}
        </button>
      ) : (
        <input
          className="ledger-input"
          value={token ? "" : value}
          placeholder={token ? shownToken(value, blankText) : undefined}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
      <button
        className="review-single-chevron"
        type="button"
        aria-label="Choices"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      />
      {open ? (
        <div className="review-single-menu">
          {date && token ? (
            <DateField
              allowFuture
              value=""
              onValue={(next) => {
                if (next) {
                  onChange(next);
                  setOpen(false);
                }
              }}
            />
          ) : null}
          {actions.map((action) => (
            <button
              key={action.value}
              type="button"
              onClick={() => {
                onAction(action.value);
                setOpen(false);
              }}
            >
              {action.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function calendarIso(value: string): string | null {
  const text = value.trim();
  if (text === "") {
    return "";
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    return text;
  }
  const printed = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/.exec(text);
  if (!printed) {
    return null;
  }
  return `${printed[3]}-${printed[2].padStart(2, "0")}-${printed[1].padStart(2, "0")}`;
}

function formatIso(value: string): string {
  const [year, month, day] = value.split("-");
  if (!year || !month || !day) {
    return value;
  }
  return `${day}-${month}-${year}`;
}

const CREATE_PURCHASE_ORDER = "__create_purchase_order";

/**
 * Create an open purchase order and hand its number back to the invoice.
 * The fields match the purchase-order page.
 */
function PurchaseOrderDialog({
  suppliers,
  supplierName,
  currency,
  onClose,
  onCreated,
}: {
  suppliers: { id: string; registered_name: string }[];
  supplierName: string;
  currency: string;
  onClose: () => void;
  onCreated: (reference: string) => Promise<void>;
}): ReactElement {
  const [error, setError] = useState("");
  const matched = suppliers.find(
    (supplier) =>
      supplier.registered_name.trim().toLowerCase() === supplierName.trim().toLowerCase(),
  );
  const code = /^[A-Za-z]{3}$/.test(currency.trim()) ? currency.trim().toUpperCase() : "INR";
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const reference = String(data.get("po_reference") || "");
    try {
      await createPurchaseOrder({
        po_reference: reference,
        supplier_id: String(data.get("supplier_id") || ""),
        authorised_amount: String(data.get("authorised_amount") || ""),
        currency: String(data.get("currency") || ""),
        issued_on: String(data.get("issued_on") || ""),
        expires_on: String(data.get("expires_on") || ""),
      });
      await onCreated(reference.trim());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The purchase order was not saved.");
    }
  }
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <form
        className="ledger-dialog ledger-form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="invoice-po-title"
        onSubmit={(event) => void onSubmit(event)}
      >
        <h2 id="invoice-po-title">Create purchase order</h2>
        <label className="ledger-field">
          Supplier
          <select
            className="ledger-select"
            name="supplier_id"
            required
            defaultValue={matched?.id ?? ""}
          >
            <option value="" disabled>
              Choose a supplier
            </option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.registered_name}
              </option>
            ))}
          </select>
        </label>
        {suppliers.length === 0 ? (
          <p className="ledger-note">
            An administrator must turn on purchase orders for a supplier before an order can be
            created.
          </p>
        ) : null}
        <label className="ledger-field">
          Purchase order number
          <input className="ledger-input" name="po_reference" required />
        </label>
        <label className="ledger-field">
          Authorised amount
          <input className="ledger-input" name="authorised_amount" inputMode="decimal" required />
        </label>
        <label className="ledger-field">
          Currency
          <input
            className="ledger-input"
            name="currency"
            defaultValue={code}
            maxLength={3}
            required
          />
        </label>
        <label className="ledger-field">
          Issued on
          <input className="ledger-input" name="issued_on" type="date" required />
        </label>
        <label className="ledger-field">
          Expires on
          <input className="ledger-input" name="expires_on" type="date" required />
        </label>
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button className="ledger-button" type="submit">
            Create purchase order
          </button>
          <button className="ledger-button-quiet" type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}

function SupplierRequestDialog({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: (message: string) => void;
}): ReactElement {
  const [error, setError] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      await requestSupplier({
        registered_name: String(data.get("registered_name") || ""),
        tax_registration_number: String(data.get("tax_registration_number") || "") || null,
        note: String(data.get("note") || ""),
      });
      onSaved("The administrator can add that supplier.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The request was not saved.");
    }
  }
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <form
        className="ledger-dialog ledger-form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="supplier-request-title"
        onSubmit={(event) => void onSubmit(event)}
      >
        <h2 id="supplier-request-title">Request new supplier</h2>
        <p className="ledger-note">An administrator adds the supplier. This request does not.</p>
        <label className="ledger-field">
          Supplier name
          <input className="ledger-input" name="registered_name" required />
        </label>
        <label className="ledger-field">
          GSTIN
          <input className="ledger-input" name="tax_registration_number" />
        </label>
        <label className="ledger-field">
          Note
          <input className="ledger-input" name="note" />
        </label>
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button className="ledger-button" type="submit">
            Send request
          </button>
          <button className="ledger-button-quiet" type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}

function fieldActions(name: string, suffix: string | null): { value: string; label: string }[] {
  const actions: { value: string; label: string }[] = [];
  if (
    name === "supplier_phone" ||
    name === "supplier_email" ||
    name === "amount_in_words" ||
    name === "payment_terms"
  ) {
    actions.push({ value: LEAVE_BLANK, label: "Leave blank" });
  }
  if (name === "amount_in_words") {
    actions.push({ value: GENERATE, label: "Generate automatically" });
  }
  if (name === "supplier_tax_number_reviewed") {
    actions.push({ value: UNREGISTERED, label: "Mark unregistered" });
  }
  if (
    name === "customer_shipping_address" ||
    name === "customer_gstin" ||
    suffix === "hsn" ||
    suffix === "unit" ||
    suffix === "quantity"
  ) {
    actions.push({ value: NOT_APPLICABLE, label: "Mark not applicable" });
  }
  if (name === "discount_amount" || suffix === "discount") {
    actions.push({ value: NO_DISCOUNT, label: "Confirm no discount" });
  }
  if (
    suffix === "taxable" ||
    suffix === "cgst" ||
    suffix === "sgst" ||
    suffix === "igst" ||
    suffix === "total" ||
    name === "subtotal" ||
    name === "discount_amount" ||
    name === "taxable_amount" ||
    name === "cgst_amount" ||
    name === "sgst_amount" ||
    name === "igst_amount"
  ) {
    actions.push({ value: CALCULATE, label: "Calculate" });
  }
  if (
    name === "supplier_address" ||
    name === "supplier_tax_number_reviewed" ||
    name === "supplier_state" ||
    name === "supplier_phone" ||
    name === "supplier_email"
  ) {
    actions.push({ value: "use-supplier", label: "Fetch from supplier master" });
  }
  if (
    name === "customer_billing_address" ||
    name === "customer_shipping_address" ||
    name === "customer_gstin" ||
    name === "customer_state"
  ) {
    actions.push({ value: "use-customer", label: "Fetch from customer master" });
  }
  return actions;
}

function lineSuffix(name: string): string | null {
  if (!name.startsWith("line_")) {
    return null;
  }
  const rest = name.slice("line_".length);
  const split = rest.indexOf("_");
  if (split > 0 && /^\d+$/.test(rest.slice(0, split))) {
    return rest.slice(split + 1);
  }
  return rest;
}

function withCurrent(options: string[], value: string): string[] {
  if (!value || value.startsWith("__") || options.includes(value)) {
    return options;
  }
  return [value, ...options];
}

function moneyCents(value: string): bigint | null {
  const text = value.trim();
  if (!text || text.startsWith("__") || !/^-?\d+(\.\d+)?$/.test(text)) {
    return null;
  }
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = text.slice(negative ? 1 : 0).split(".");
  const digits = `${fraction}000`;
  let cents = BigInt(whole) * 100n + BigInt(digits.slice(0, 2));
  if (digits[2] >= "5") {
    cents += 1n;
  }
  return negative ? -cents : cents;
}

function centsText(cents: bigint): string {
  const sign = cents < 0n ? "-" : "";
  const absolute = cents < 0n ? -cents : cents;
  const fraction = (absolute % 100n).toString().padStart(2, "0");
  return `${sign}${absolute / 100n}.${fraction}`;
}

function optionalCents(value: string): bigint | null {
  const text = value.trim();
  if (!text || text.startsWith("__")) {
    return 0n;
  }
  return moneyCents(text);
}

function componentCents(value: string): bigint | null {
  const text = value.trim();
  if (!text) {
    return 0n;
  }
  return moneyCents(text);
}

function grandFieldState(
  draft: Record<string, string>,
  approvedGrand: string | null,
): { tone: "ready" | "wrong" | "plain"; sum: string; shown: string } {
  const subtotal = moneyCents(draft.subtotal ?? "");
  const discount = optionalCents(draft.discount_amount ?? "");
  const charges = optionalCents(draft.additional_charges ?? "");
  const tax = optionalCents(draft.tax_total ?? "");
  const raw = (draft.grand_total ?? "").trim();
  const shown = raw.startsWith("__") ? tokenLabel(raw) || raw : raw;
  if (subtotal === null || discount === null || charges === null || tax === null) {
    return { tone: "plain", sum: "", shown };
  }
  const sum = subtotal - discount + charges + tax;
  const current = moneyCents(raw);
  const approved = approvedGrand === null ? null : moneyCents(approvedGrand);
  const matches = current !== null && current === sum;
  const accepted = approved !== null && current !== null && approved === current;
  return {
    tone: matches || accepted ? "ready" : "wrong",
    sum: centsText(sum),
    shown,
  };
}

function taxFieldState(
  draft: Record<string, string>,
  approvedTax: string | null,
  awaiting: boolean,
): { tone: "ready" | "wrong" | "plain"; sum: string } {
  const parts = ["cgst_amount", "sgst_amount", "igst_amount"].map((name) =>
    componentCents(draft[name] ?? ""),
  );
  const current = moneyCents(draft.tax_total ?? "");
  if (current === null || parts.some((part) => part === null)) {
    return { tone: "plain", sum: "" };
  }
  const sum = parts.reduce((total: bigint, part) => total + (part ?? 0n), 0n);
  const approved = approvedTax === null ? null : moneyCents(approvedTax);
  const tone = (current === sum && !awaiting) || approved === current ? "ready" : "wrong";
  return { tone, sum: centsText(sum) };
}

function shownToken(value: string, blankText?: string): string {
  if (value === LEAVE_BLANK && blankText) {
    return blankText;
  }
  return tokenLabel(value);
}

function tokenLabel(value: string): string {
  if (value === LEAVE_BLANK) {
    return "Left blank";
  }
  if (value === UNREGISTERED) {
    return "Unregistered";
  }
  if (value === NOT_APPLICABLE) {
    return "Not applicable";
  }
  if (value === NO_DISCOUNT) {
    return "No discount";
  }
  if (value === CALCULATE) {
    return "Calculate";
  }
  if (value === FROM_TERMS) {
    return "From payment terms";
  }
  if (value === GENERATE) {
    return "Generated from the total";
  }
  return "";
}

function DecisionActions({
  invoiceId,
  version,
  onRun,
  duplicateOpen,
}: {
  invoiceId: string;
  version: number;
  onRun: (action: () => Promise<unknown>) => Promise<void>;
  duplicateOpen: boolean;
}): ReactElement {
  const [decision, setDecision] = useState("approved");
  const held = decision === "approved" && duplicateOpen;
  return (
    <form
      className="ledger-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (held) {
          return;
        }
        const data = new FormData(event.currentTarget);
        const reason = decision === "approved" ? "" : String(data.get("reason") ?? "");
        void onRun(() => decideInvoice(invoiceId, version, String(data.get("decision")), reason));
      }}
    >
      <h2>Decision</h2>
      <label className="ledger-field">
        Decision
        <select
          className="ledger-select"
          name="decision"
          value={decision}
          onChange={(event) => setDecision(event.target.value)}
        >
          <option value="approved">Approve</option>
          <option value="returned">Return</option>
          <option value="rejected">Reject</option>
        </select>
      </label>
      {decision === "approved" ? null : (
        <label className="ledger-field">
          Reason
          <input className="ledger-input" name="reason" required />
        </label>
      )}
      <button className="ledger-button" type="submit" disabled={held}>
        Record decision
      </button>
      {held ? (
        <p className="ledger-note">
          Compare the duplicate and choose Proceed anyway before approval.
        </p>
      ) : null}
    </form>
  );
}
