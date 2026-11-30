import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactElement } from "react";

import { createPurchaseOrder, listPurchaseOrders, type PurchaseOrder } from "../api";
import { SearchIcon, SettingsIcon } from "../components/Icons";

/**
 * Purchase orders for suppliers an administrator has marked as requiring one.
 * The available list shows the order number and Settings. Used purchase orders,
 * beside Add purchase order, shows each used order and the invoice number.
 * Search matches the order number or the supplier name on the available list.
 * An order can be stored on one invoice. Settings and the used table show who
 * created it. Clerks and administrators can create
 * an order. They cannot turn the supplier switch on from this page, and an
 * existing order is not edited here.
 */
export function PurchaseOrdersPage(): ReactElement {
  const queryClient = useQueryClient();
  const orders = useQuery({ queryKey: ["purchase-orders"], queryFn: listPurchaseOrders });
  const [adding, setAdding] = useState(false);
  const [viewing, setViewing] = useState<PurchaseOrder | null>(null);
  const [usedView, setUsedView] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const needle = search.trim().toLocaleLowerCase();
  const available = (orders.data?.items ?? []).filter(
    (order) =>
      !order.used_by_invoice_id &&
      (needle.length === 0 ||
        order.po_reference.toLocaleLowerCase().includes(needle) ||
        order.supplier_name.toLocaleLowerCase().includes(needle)),
  );
  const used = (orders.data?.items ?? []).filter((order) => order.used_by_invoice_id);
  return (
    <>
      <div className="ledger-heading">
        <div className="ledger-actions">
          <button
            className={usedView ? "ledger-button" : "ledger-button-quiet"}
            type="button"
            aria-pressed={usedView}
            onClick={() => {
              setViewing(null);
              setUsedView((current) => !current);
            }}
          >
            Used purchase orders
          </button>
          <button
            className="ledger-button"
            type="button"
            onClick={() => {
              setViewing(null);
              setAdding(true);
            }}
          >
            Add purchase order
          </button>
        </div>
      </div>
      {usedView ? null : (
        <label className="team-search">
          <SearchIcon />
          <span className="sr-only">Search purchase orders</span>
          <input
            className="ledger-input"
            type="search"
            placeholder="Search purchase orders"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
      )}
      {message ? <p className="ledger-success">{message}</p> : null}
      {error ? <p className="ledger-alert">{error}</p> : null}
      {usedView ? (
        <section className="ledger-roster" aria-label="Used purchase orders">
          {orders.isPending ? <p className="ledger-empty">Loading purchase orders.</p> : null}
          {orders.isError ? (
            <p className="ledger-alert">The purchase orders could not be loaded.</p>
          ) : null}
          {orders.data && used.length === 0 ? (
            <p className="ledger-empty">No used purchase orders.</p>
          ) : null}
          {used.length > 0 ? (
            <div className="ledger-table-wrap">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th>Purchase order</th>
                    <th>Used for invoice number</th>
                    <th>Created by</th>
                  </tr>
                </thead>
                <tbody>
                  {used.map((order) => (
                    <tr key={order.id}>
                      <td>{order.po_reference}</td>
                      <td>{order.used_by_invoice_number || "No invoice number"}</td>
                      <td>{order.created_by_name || "Not recorded"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      ) : (
        <section className="ledger-roster" aria-label="Purchase orders">
          {orders.isPending ? <p className="ledger-empty">Loading purchase orders.</p> : null}
          {orders.isError ? (
            <p className="ledger-alert">The purchase orders could not be loaded.</p>
          ) : null}
          {orders.data && orders.data.items.length === 0 ? (
            <p className="ledger-empty">No purchase orders yet.</p>
          ) : null}
          {orders.data &&
          orders.data.items.length > 0 &&
          available.length === 0 &&
          needle.length === 0 ? (
            <p className="ledger-empty">No purchase orders are available.</p>
          ) : null}
          {orders.data && available.length === 0 && needle.length > 0 ? (
            <p className="ledger-empty">No purchase orders found.</p>
          ) : null}
          {available.map((order) => (
            <button
              className="team-row"
              type="button"
              key={order.id}
              data-inactive={order.status === "open" ? "false" : "true"}
              aria-label={`Settings for ${order.po_reference}`}
              onClick={() => {
                setAdding(false);
                setViewing(order);
              }}
            >
              <span className="team-identity">
                <span className="ledger-list-name">{order.po_reference}</span>
              </span>
              <span className="team-gear" aria-hidden="true">
                <SettingsIcon />
              </span>
            </button>
          ))}
        </section>
      )}
      {viewing ? (
        <>
          <button
            className="ledger-dialog-scrim"
            type="button"
            aria-label="Close"
            onClick={() => setViewing(null)}
          />
          <div
            className="ledger-dialog ledger-form"
            role="dialog"
            aria-modal="true"
            aria-labelledby="po-settings-title"
          >
            <h2 id="po-settings-title">Purchase order settings</h2>
            <label className="ledger-field">
              Purchase order number
              <input className="ledger-input" value={viewing.po_reference} readOnly />
            </label>
            <label className="ledger-field">
              Supplier
              <input className="ledger-input" value={viewing.supplier_name} readOnly />
            </label>
            <label className="ledger-field">
              Authorised amount
              <input
                className="ledger-input"
                value={
                  viewing.authorised_amount
                    ? `${viewing.authorised_amount} ${viewing.currency}`
                    : "Not set"
                }
                readOnly
              />
            </label>
            <label className="ledger-field">
              Issued on
              <input className="ledger-input" value={viewing.issued_on ?? "Not set"} readOnly />
            </label>
            <label className="ledger-field">
              Expires on
              <input className="ledger-input" value={viewing.expires_on ?? "Not set"} readOnly />
            </label>
            <label className="ledger-field">
              Status
              <input className="ledger-input" value={viewing.status} readOnly />
            </label>
            <label className="ledger-field">
              Created by
              <input
                className="ledger-input"
                value={viewing.created_by_name || "Not recorded"}
                readOnly
              />
            </label>
            <div className="ledger-actions">
              <button
                className="ledger-button-quiet"
                type="button"
                onClick={() => setViewing(null)}
              >
                Close
              </button>
            </div>
          </div>
        </>
      ) : null}
      {adding ? (
        <>
          <button
            className="ledger-dialog-scrim"
            type="button"
            aria-label="Close"
            onClick={() => setAdding(false)}
          />
          <form
            className="ledger-dialog ledger-form"
            role="dialog"
            aria-modal="true"
            aria-labelledby="po-form-title"
            onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              setError("");
              void createPurchaseOrder({
                po_reference: String(data.get("po_reference") || ""),
                supplier_id: String(data.get("supplier_id") || ""),
                authorised_amount: String(data.get("authorised_amount") || ""),
                currency: String(data.get("currency") || ""),
                issued_on: String(data.get("issued_on") || ""),
                expires_on: String(data.get("expires_on") || ""),
              })
                .then(async () => {
                  setAdding(false);
                  setMessage("Purchase order added.");
                  await queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
                })
                .catch((caught: unknown) => {
                  setMessage("");
                  setError(
                    caught instanceof Error ? caught.message : "The purchase order was not saved.",
                  );
                });
            }}
          >
            <h2 id="po-form-title">Add purchase order</h2>
            <label className="ledger-field">
              Supplier
              <select className="ledger-select" name="supplier_id" required defaultValue="">
                <option value="" disabled>
                  Choose a supplier
                </option>
                {orders.data?.suppliers.map((supplier) => (
                  <option key={supplier.id} value={supplier.id}>
                    {supplier.registered_name}
                  </option>
                ))}
              </select>
            </label>
            {orders.data && orders.data.suppliers.length === 0 ? (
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
              <input
                className="ledger-input"
                name="authorised_amount"
                inputMode="decimal"
                required
              />
            </label>
            <label className="ledger-field">
              Currency
              <input
                className="ledger-input"
                name="currency"
                defaultValue="INR"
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
            <div className="ledger-actions">
              <button className="ledger-button" type="submit">
                Add purchase order
              </button>
              <button
                className="ledger-button-quiet"
                type="button"
                onClick={() => setAdding(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        </>
      ) : null}
    </>
  );
}
