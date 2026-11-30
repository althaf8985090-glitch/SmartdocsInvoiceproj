import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import { createCustomer, listCustomers, updateCustomer, type Customer } from "../../api";
import { SearchIcon, SettingsIcon } from "../../components/Icons";

/**
 * Customer master. The list shows the name and Settings. The GSTIN, addresses,
 * state, and active state stay in that form. Search filters the names.
 * A customer that invoices already use is deactivated, not deleted.
 *
 */
export function CustomersPage(): ReactElement {
  const queryClient = useQueryClient();
  const customers = useQuery({ queryKey: ["customers"], queryFn: listCustomers });
  const [editing, setEditing] = useState<Customer | null>(null);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState("");
  const [search, setSearch] = useState("");
  const visible = (customers.data?.items ?? []).filter((customer) =>
    customer.registered_name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  );
  async function refresh(): Promise<void> {
    await queryClient.invalidateQueries({ queryKey: ["customers"] });
  }
  return (
    <>
      <div className="ledger-heading">
        <div className="ledger-actions">
          <button
            className="ledger-button"
            type="button"
            onClick={() => {
              setEditing(null);
              setAdding(true);
              setMessage("");
            }}
          >
            Add customer
          </button>
        </div>
      </div>
      <label className="team-search">
        <SearchIcon />
        <span className="sr-only">Search customers</span>
        <input
          className="ledger-input"
          type="search"
          placeholder="Search customers"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {message ? <p className="ledger-success">{message}</p> : null}
      <section className="ledger-roster" aria-label="Customers">
        {customers.isPending ? <p className="ledger-empty">Loading customers.</p> : null}
        {customers.isError ? (
          <p className="ledger-alert">The customer list could not be loaded.</p>
        ) : null}
        {customers.data && customers.data.items.length === 0 ? (
          <p className="ledger-empty">No customers yet.</p>
        ) : null}
        {customers.data && customers.data.items.length > 0 && visible.length === 0 ? (
          <p className="ledger-empty">No customers found.</p>
        ) : null}
        {visible.map((customer) => (
          <button
            className="team-row"
            type="button"
            key={customer.id}
            data-inactive={customer.is_active ? "false" : "true"}
            aria-label={`Settings for ${customer.registered_name}`}
            onClick={() => {
              setAdding(false);
              setEditing(customer);
              setMessage("");
            }}
          >
            <span className="team-identity">
              <span className="ledger-list-name">{customer.registered_name}</span>
            </span>
            <span className="team-gear" aria-hidden="true">
              <SettingsIcon />
            </span>
          </button>
        ))}
      </section>
      {adding || editing ? (
        <CustomerForm
          key={editing?.id ?? "new"}
          customer={editing}
          onCancel={() => {
            setAdding(false);
            setEditing(null);
          }}
          onSaved={async (text) => {
            setMessage(text);
            setAdding(false);
            setEditing(null);
            await refresh();
          }}
        />
      ) : null}
    </>
  );
}

function CustomerForm({
  customer,
  onCancel,
  onSaved,
}: {
  customer: Customer | null;
  onCancel: () => void;
  onSaved: (message: string) => Promise<void>;
}): ReactElement {
  const [error, setError] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const body = {
      registered_name: String(data.get("registered_name")),
      tax_registration_number: String(data.get("tax_registration_number") || "") || null,
      billing_address: String(data.get("billing_address") || ""),
      shipping_address: String(data.get("shipping_address") || ""),
      state: String(data.get("state") || ""),
    };
    setError("");
    try {
      if (customer) {
        await updateCustomer(customer.id, { ...body, is_active: data.get("is_active") === "on" });
        await onSaved("Customer updated.");
      } else {
        await createCustomer(body);
        await onSaved("Customer added.");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The customer was not saved.");
    }
  }
  const title = customer ? "Customer settings" : "Add customer";
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onCancel} />
      <form
        className="ledger-dialog ledger-form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="customer-form-title"
        onSubmit={(event) => void onSubmit(event)}
      >
        <h2 id="customer-form-title">{title}</h2>
        <label className="ledger-field">
          Registered name
          <input
            className="ledger-input"
            name="registered_name"
            defaultValue={customer?.registered_name ?? ""}
            required
          />
        </label>
        <label className="ledger-field">
          GSTIN
          <input
            className="ledger-input"
            name="tax_registration_number"
            defaultValue={customer?.tax_registration_number ?? ""}
          />
        </label>
        <label className="ledger-field">
          Billing address
          <input
            className="ledger-input"
            name="billing_address"
            defaultValue={customer?.billing_address ?? ""}
          />
        </label>
        <label className="ledger-field">
          Shipping address
          <input
            className="ledger-input"
            name="shipping_address"
            defaultValue={customer?.shipping_address ?? ""}
          />
        </label>
        <label className="ledger-field">
          State
          <input className="ledger-input" name="state" defaultValue={customer?.state ?? ""} />
        </label>
        {customer ? (
          <label className="ledger-check">
            <input name="is_active" type="checkbox" defaultChecked={customer.is_active} />
            Active
          </label>
        ) : null}
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button className="ledger-button" type="submit">
            {customer ? "Save customer" : "Add customer"}
          </button>
          <button className="ledger-button-quiet" type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}
