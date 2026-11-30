import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactElement, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";

import { dashboard, listInvoices, type Account } from "../api";

type NavItem = { to: string; label: string; end?: boolean; badge?: number };

/**
 * Signed-in frame patterned on the tour CRM: a white bar, blue active links,
 * and the account menu on the right. Administrators and clerks still see
 * different sections.
 */
export function Shell({
  account,
  locked = false,
  onLogout,
  children,
}: {
  account: Account;
  locked?: boolean;
  onLogout: () => void;
  children: ReactNode;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const totals = useQuery({
    queryKey: ["dashboard"],
    queryFn: dashboard,
    enabled: !locked,
  });
  const pending = totals.data?.counts.PENDING_APPROVAL ?? 0;
  const items: NavItem[] =
    account.role === "admin"
      ? [
          { to: "/admin/invoices", label: "Invoices", badge: pending },
          { to: "/admin/suppliers", label: "Suppliers" },
          { to: "/admin/customers", label: "Customers" },
          { to: "/admin/purchase-orders", label: "Purchase orders" },
          { to: "/admin/team", label: "Team" },
          { to: "/admin/audit", label: "Audit log" },
        ]
      : [
          { to: "/clerk", label: "Dashboard", end: true },
          { to: "/clerk/invoices", label: "My invoices" },
          { to: "/clerk/purchase-orders", label: "Purchase orders" },
        ];
  const home = account.role === "admin" ? "/admin/invoices" : "/clerk";
  const reviewMode = useLocation().pathname.startsWith("/invoices/");
  const name = account.full_name || account.email;
  const initial = name.charAt(0).toUpperCase() || "U";
  useEffect(() => {
    if (!open) {
      return;
    }
    function onPointer(event: MouseEvent): void {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKey(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div
      className={
        locked ? "ledger ledger-locked" : reviewMode ? "ledger ledger-review-mode" : "ledger"
      }
    >
      <header className="ledger-bar">
        <div className="ledger-bar-inner">
          <div className="ledger-bar-start">
            <Link className="ledger-brand" to={home} aria-label="SmartDocs home">
              <img src="/smartdocs-logo.png" alt="SmartDocs" />
            </Link>
            {locked ? null : <InvoiceNumberSearch />}
          </div>
          {locked ? null : (
            <nav className="ledger-nav" aria-label="Sections">
              {items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) => (isActive ? "is-active" : undefined)}
                >
                  {item.label}
                  {item.badge ? <span className="ledger-count">{item.badge}</span> : null}
                </NavLink>
              ))}
            </nav>
          )}
          <div className="ledger-bar-tools">
            <div className="ledger-account" ref={menuRef}>
              <button
                className="ledger-avatar-btn"
                type="button"
                aria-label="Account menu"
                aria-expanded={open}
                aria-haspopup="menu"
                onClick={() => setOpen((value) => !value)}
              >
                <MenuIcon />
                <span className="ledger-avatar" aria-hidden="true">
                  {initial}
                </span>
                <span className="ledger-avatar-name">{name}</span>
              </button>
              {open ? (
                <div className="ledger-popover" role="menu">
                  <div className="ledger-popover-id">
                    <strong>{name}</strong>
                    <span>{account.email}</span>
                    <small>{account.role === "admin" ? "Administrator" : "Clerk"}</small>
                  </div>
                  {locked ? null : (
                    <div className="ledger-popover-links">
                      {items.map((item) => (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.end}
                          className={({ isActive }) => (isActive ? "is-active" : undefined)}
                          onClick={() => setOpen(false)}
                        >
                          {item.label}
                          {item.badge ? <span className="ledger-count">{item.badge}</span> : null}
                        </NavLink>
                      ))}
                    </div>
                  )}
                  {locked || account.role !== "admin" ? null : (
                    <NavLink
                      className={({ isActive }) =>
                        isActive ? "ledger-account-link is-active" : "ledger-account-link"
                      }
                      role="menuitem"
                      to="/admin/settings"
                      onClick={() => setOpen(false)}
                    >
                      Settings
                    </NavLink>
                  )}
                  {locked || account.role !== "clerk" ? null : (
                    <NavLink
                      className={({ isActive }) =>
                        isActive ? "ledger-account-link is-active" : "ledger-account-link"
                      }
                      role="menuitem"
                      to="/clerk/profile"
                      onClick={() => setOpen(false)}
                    >
                      My profile
                    </NavLink>
                  )}
                  <button
                    className="ledger-signout"
                    type="button"
                    role="menuitem"
                    onClick={onLogout}
                  >
                    Sign out
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      </header>
      <main className="ledger-content">{children}</main>
    </div>
  );
}

function MenuIcon(): ReactElement {
  return (
    <svg className="ledger-hamburger" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M4 7h16M4 12h16M4 17h16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}

/**
 * Finds invoices by number inside the caller's own list.
 * A clerk does not see another employee's invoices.
 */
function InvoiceNumberSearch(): ReactElement {
  const navigate = useNavigate();
  const boxRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const needle = query.trim();
  const invoices = useQuery({
    queryKey: ["invoices", "nav", needle],
    queryFn: () => listInvoices("all", { number: needle, limit: 8 }),
    enabled: needle.length > 0,
  });
  const matches = invoices.data?.items ?? [];
  useEffect(() => {
    if (!open) {
      return;
    }
    function onPointer(event: MouseEvent): void {
      if (boxRef.current && !boxRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, [open]);
  return (
    <div className="ledger-nav-search" ref={boxRef}>
      <input
        className="ledger-input"
        type="search"
        aria-label="Search by invoice number"
        placeholder="Invoice number"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setOpen(false);
          }
          if (event.key === "Enter" && matches[0]) {
            navigate(`/invoices/${matches[0].id}`);
            setQuery("");
            setOpen(false);
          }
        }}
      />
      {open && needle ? (
        <div className="ledger-search-results">
          {invoices.isPending ? (
            <p>Searching.</p>
          ) : matches.length === 0 ? (
            <p>No invoice with that number.</p>
          ) : (
            matches.map((item) => (
              <Link
                key={item.id}
                to={`/invoices/${item.id}`}
                onClick={() => {
                  setQuery("");
                  setOpen(false);
                }}
              >
                <strong>{item.invoice_number}</strong>
                <span>{item.supplier_name || item.original_filename}</span>
              </Link>
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
