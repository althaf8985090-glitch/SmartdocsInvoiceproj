import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import {
  acceptSupplierRequest,
  createSupplier,
  dismissSupplierRequest,
  listSupplierRequests,
  listSuppliers,
  updateSupplier,
  type Supplier,
  type SupplierRequest,
} from "../../api";
import { SearchIcon, SettingsIcon } from "../../components/Icons";

/**
 * Supplier master. The list shows the name and Settings. The tax number,
 * approval limit, aliases, and active state stay in that form. Search filters
 * the names. A supplier that invoices already use is deactivated, not deleted.
 *
 */
export function SuppliersPage(): ReactElement {
  const queryClient = useQueryClient();
  const suppliers = useQuery({ queryKey: ["suppliers"], queryFn: listSuppliers });
  const requests = useQuery({ queryKey: ["supplier-requests"], queryFn: listSupplierRequests });
  const [editingId, setEditingId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [accepting, setAccepting] = useState<SupplierRequest | null>(null);
  const [message, setMessage] = useState("");
  const [requestError, setRequestError] = useState("");
  const [search, setSearch] = useState("");
  const visible = (suppliers.data?.items ?? []).filter((supplier) =>
    supplier.registered_name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  );
  const editing =
    (suppliers.data?.items ?? []).find((supplier) => supplier.id === editingId) ?? null;
  async function refresh(): Promise<void> {
    await queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    await queryClient.invalidateQueries({ queryKey: ["supplier-requests"] });
  }
  return (
    <>
      <div className="ledger-heading">
        <div className="ledger-actions">
          <button
            className="ledger-button"
            type="button"
            onClick={() => {
              setEditingId(null);
              setAccepting(null);
              setAdding(true);
              setMessage("");
            }}
          >
            <PlusIcon /> Add supplier
          </button>
        </div>
      </div>
      <label className="team-search">
        <SearchIcon />
        <span className="sr-only">Search suppliers</span>
        <input
          className="ledger-input"
          type="search"
          placeholder="Search suppliers"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {message ? <p className="ledger-success">{message}</p> : null}
      {requestError ? <p className="ledger-alert">{requestError}</p> : null}
      {requests.data && requests.data.items.length > 0 ? (
        <section className="ledger-roster" aria-label="Supplier requests">
          <h2>Supplier requests</h2>
          {requests.data.items.map((item) => (
            <article className="ledger-person" key={item.id}>
              <div className="ledger-person-id">
                <strong>{item.registered_name}</strong>
                <p className="ledger-note">{item.tax_registration_number || "No GSTIN given"}</p>
                {item.note ? <p className="ledger-note">{item.note}</p> : null}
              </div>
              <div className="ledger-row-actions">
                <button
                  className="ledger-button"
                  type="button"
                  onClick={() => {
                    setAdding(false);
                    setEditingId(null);
                    setAccepting(item);
                    setMessage("");
                    setRequestError("");
                  }}
                >
                  Accept
                </button>
                <button
                  className="ledger-button-quiet"
                  type="button"
                  onClick={() => {
                    setRequestError("");
                    void dismissSupplierRequest(item.id)
                      .then(() => refresh())
                      .catch((caught: unknown) => {
                        setRequestError(
                          caught instanceof Error
                            ? caught.message
                            : "The request was not rejected.",
                        );
                      });
                  }}
                >
                  Reject
                </button>
              </div>
            </article>
          ))}
        </section>
      ) : null}
      <section className="ledger-roster" aria-label="Suppliers">
        {suppliers.isPending ? <p className="ledger-empty">Loading suppliers.</p> : null}
        {suppliers.isError ? (
          <p className="ledger-alert">The supplier list could not be loaded.</p>
        ) : null}
        {suppliers.data && suppliers.data.items.length === 0 ? (
          <p className="ledger-empty">No suppliers yet.</p>
        ) : null}
        {suppliers.data && suppliers.data.items.length > 0 && visible.length === 0 ? (
          <p className="ledger-empty">No suppliers found.</p>
        ) : null}
        {visible.map((supplier) => (
          <button
            className="team-row"
            type="button"
            key={supplier.id}
            data-inactive={supplier.is_active ? "false" : "true"}
            aria-label={`Settings for ${supplier.registered_name}`}
            onClick={() => {
              setAdding(false);
              setAccepting(null);
              setEditingId(supplier.id);
              setMessage("");
              void refresh();
            }}
          >
            <span className="team-identity">
              <span className="ledger-list-name">{supplier.registered_name}</span>
            </span>
            <span className="team-gear" aria-hidden="true">
              <SettingsIcon />
            </span>
          </button>
        ))}
      </section>
      {adding || editing || accepting ? (
        <SupplierForm
          key={editing ? supplierFormKey(editing) : (accepting?.id ?? "new")}
          supplier={editing}
          request={accepting}
          onCancel={() => {
            setAdding(false);
            setEditingId(null);
            setAccepting(null);
          }}
          onSaved={async (text) => {
            setMessage(text);
            setAdding(false);
            setEditingId(null);
            setAccepting(null);
            await refresh();
          }}
        />
      ) : null}
    </>
  );
}

function supplierFormKey(supplier: Supplier): string {
  return [
    supplier.id,
    supplier.registered_name,
    supplier.tax_registration_number ?? "",
    supplier.address,
    supplier.state,
    supplier.phone,
    supplier.email,
    supplier.approval_threshold ?? "",
    supplier.threshold_currency,
    String(supplier.po_required),
    String(supplier.is_active),
    supplier.aliases.join("\n"),
  ].join("\u0001");
}

function SupplierForm({
  supplier,
  request,
  onCancel,
  onSaved,
}: {
  supplier: Supplier | null;
  request?: SupplierRequest | null;
  onCancel: () => void;
  onSaved: (message: string) => Promise<void>;
}): ReactElement {
  const [error, setError] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const aliases = String(data.get("aliases"))
      .split(/\n|,/)
      .map((alias) => alias.trim())
      .filter(Boolean);
    const body = {
      registered_name: String(data.get("registered_name")),
      tax_registration_number: String(data.get("tax_registration_number") || "") || null,
      address: String(data.get("address") || ""),
      state: String(data.get("state") || ""),
      phone: String(data.get("phone") || ""),
      email: String(data.get("email") || ""),
      po_required: data.get("po_required") === "on",
      aliases,
      approval_threshold: String(data.get("approval_threshold") || ""),
      threshold_currency: String(data.get("threshold_currency") || ""),
    };
    setError("");
    try {
      if (supplier) {
        await updateSupplier(supplier.id, { ...body, is_active: data.get("is_active") === "on" });
        await onSaved("Supplier updated.");
      } else if (request) {
        await acceptSupplierRequest(request.id, body);
        await onSaved("Supplier added.");
      } else {
        await createSupplier(body);
        await onSaved("Supplier added.");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The supplier was not saved.");
    }
  }
  const title = supplier ? "Supplier settings" : request ? "Accept supplier" : "Add supplier";
  const name = supplier?.registered_name ?? request?.registered_name ?? "";
  const taxNumber = supplier?.tax_registration_number ?? request?.tax_registration_number ?? "";
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onCancel} />
      <form
        className="ledger-dialog ledger-form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="supplier-form-title"
        onSubmit={(event) => void onSubmit(event)}
      >
        <h2 id="supplier-form-title">{title}</h2>
        {request?.note ? <p className="ledger-note">{request.note}</p> : null}
        <label className="ledger-field">
          Registered name
          <input className="ledger-input" name="registered_name" defaultValue={name} required />
        </label>
        <label className="ledger-field">
          Tax registration number
          <input className="ledger-input" name="tax_registration_number" defaultValue={taxNumber} />
        </label>
        <label className="ledger-field">
          Address
          <input className="ledger-input" name="address" defaultValue={supplier?.address ?? ""} />
        </label>
        <label className="ledger-field">
          State
          <input className="ledger-input" name="state" defaultValue={supplier?.state ?? ""} />
        </label>
        <label className="ledger-field">
          Phone
          <input className="ledger-input" name="phone" defaultValue={supplier?.phone ?? ""} />
        </label>
        <label className="ledger-field">
          Email
          <input className="ledger-input" name="email" defaultValue={supplier?.email ?? ""} />
        </label>
        <label className="ledger-field">
          Approval limit
          <input
            className="ledger-input"
            name="approval_threshold"
            inputMode="decimal"
            defaultValue={supplier?.approval_threshold ?? ""}
            required
          />
        </label>
        <label className="ledger-field">
          Limit currency
          <input
            className="ledger-input"
            name="threshold_currency"
            defaultValue={supplier?.threshold_currency || "INR"}
            maxLength={3}
            required
          />
        </label>
        <label className="ledger-check">
          <input
            name="po_required"
            type="checkbox"
            defaultChecked={supplier?.po_required ?? false}
          />
          Purchase orders required
        </label>
        <label className="ledger-field">
          Aliases
          <textarea
            className="ledger-textarea"
            name="aliases"
            rows={3}
            defaultValue={supplier?.aliases.join("\n") ?? ""}
            placeholder="One alias on each line"
          />
        </label>
        {supplier ? (
          <label className="ledger-check">
            <input name="is_active" type="checkbox" defaultChecked={supplier.is_active} />
            Active
          </label>
        ) : null}
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button className="ledger-button" type="submit">
            {supplier ? "Save supplier" : request ? "Accept supplier" : "Add supplier"}
          </button>
          <button className="ledger-button-quiet" type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}

function PlusIcon(): ReactElement {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <path
        d="M8 2.5v11M2.5 8h11"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
