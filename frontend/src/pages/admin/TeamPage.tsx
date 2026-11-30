import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent, type ReactElement } from "react";

import { createEmployee, deleteStaff, listStaff, updateStaff, type Account } from "../../api";
import { PageHeading } from "../../components/Chrome";
import { SearchIcon, SettingsIcon } from "../../components/Icons";

type TeamFilter = "all" | "clerk" | "admin";

/**
 * Staff accounts. The list matches the team directory: filters, search, and
 * a settings control for role, access, and deletion. Creating an account
 * shows the generated password once. Deletion asks for the environment pin
 * and never displays that pin.
 */
export function TeamPage({ account }: { account: Account }): ReactElement {
  const queryClient = useQueryClient();
  const staff = useQuery({ queryKey: ["staff"], queryFn: listStaff });
  const [message, setMessage] = useState("");
  const [issued, setIssued] = useState<{ email: string; password: string } | null>(null);
  const [copied, setCopied] = useState("");
  const [removing, setRemoving] = useState<Account | null>(null);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState<TeamFilter>("all");
  const [search, setSearch] = useState("");
  const [managing, setManaging] = useState<Account | null>(null);
  const [draftRole, setDraftRole] = useState<"clerk" | "admin">("clerk");
  const people = useMemo(() => staff.data ?? [], [staff.data]);
  const visible = useMemo(() => {
    const query = search.trim().toLowerCase();
    return people.filter((person) => {
      if (filter !== "all" && person.role !== filter) {
        return false;
      }
      if (!query) {
        return true;
      }
      const haystack = `${person.full_name} ${person.email} ${person.phone ?? ""}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [filter, people, search]);
  const counts = {
    all: people.length,
    clerk: people.filter((person) => person.role === "clerk").length,
    admin: people.filter((person) => person.role === "admin").length,
  };
  async function refresh(): Promise<void> {
    await queryClient.invalidateQueries({ queryKey: ["staff"] });
  }
  function openSettings(person: Account): void {
    setManaging(person);
    setDraftRole(person.role);
    setMessage("");
  }
  async function onCreate(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const role = data.get("role") === "admin" ? "admin" : "clerk";
    setMessage("");
    try {
      const created = await createEmployee({ email: String(data.get("email")), role });
      setIssued({ email: created.user.email, password: created.temporary_password });
      setCopied("");
      setCreating(false);
      form.reset();
      await refresh();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The account was not created.");
    }
  }
  async function saveRole(): Promise<void> {
    if (!managing) {
      return;
    }
    if (draftRole === managing.role) {
      setManaging(null);
      return;
    }
    setMessage("");
    try {
      await updateStaff(managing.id, { role: draftRole });
      setManaging(null);
      await refresh();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The account was not changed.");
    }
  }
  async function toggleActive(): Promise<void> {
    if (!managing) {
      return;
    }
    setMessage("");
    try {
      const updated = await updateStaff(managing.id, { is_active: !managing.is_active });
      setManaging(updated);
      await refresh();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The account was not changed.");
    }
  }
  async function copyCredentials(): Promise<void> {
    if (!issued) {
      return;
    }
    const text = `Email: ${issued.email}\nPassword: ${issued.password}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied("Copied the email and password.");
    } catch {
      setCopied("Select the email and password above and copy them.");
    }
  }
  const memberCount = staff.data
    ? `${staff.data.length} member${staff.data.length === 1 ? "" : "s"}`
    : "Loading the team.";
  return (
    <>
      <PageHeading
        title="Team"
        lead={memberCount}
        actions={
          <button className="ledger-button" type="button" onClick={() => setCreating(true)}>
            <PersonPlusIcon /> Add Team Member
          </button>
        }
      />
      <div className="team-filters" role="group" aria-label="Role">
        <FilterButton
          pressed={filter === "all"}
          label={`All (${counts.all})`}
          onClick={() => setFilter("all")}
        />
        <FilterButton
          pressed={filter === "clerk"}
          label={`Clerks (${counts.clerk})`}
          onClick={() => setFilter("clerk")}
        />
        <FilterButton
          pressed={filter === "admin"}
          label={`Administrators (${counts.admin})`}
          onClick={() => setFilter("admin")}
        />
      </div>
      <label className="team-search">
        <SearchIcon />
        <span className="sr-only">Search the team</span>
        <input
          className="ledger-input"
          type="search"
          placeholder="Search by name, email or phone..."
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {message && !managing ? (
        <p className={message === "Account deleted." ? "ledger-success" : "ledger-alert"}>
          {message}
        </p>
      ) : null}
      <section className="ledger-roster" aria-label="Staff">
        {staff.isPending ? <p className="ledger-empty">Loading the team.</p> : null}
        {staff.isError ? <p className="ledger-alert">The team could not be loaded.</p> : null}
        {staff.data && visible.length === 0 ? (
          <p className="ledger-empty">No team members found.</p>
        ) : null}
        {visible.map((person) => (
          <button
            className="team-row"
            type="button"
            key={person.id}
            data-inactive={person.is_active ? "false" : "true"}
            onClick={() => openSettings(person)}
          >
            <span className="team-identity">
              <strong>{person.full_name || person.email}</strong>
              <span className="team-badges">
                {!person.is_active ? (
                  <span className="team-badge" data-tone="off">
                    Disabled
                  </span>
                ) : null}
                {person.account_setup_required ? (
                  <span className="team-badge" data-tone="muted">
                    Setup pending
                  </span>
                ) : null}
                <span className="team-badge" data-tone={person.role}>
                  {person.role === "admin" ? "Administrator" : "Clerk"}
                </span>
              </span>
              <span className="team-email">{person.email}</span>
            </span>
            <span className="team-gear" aria-hidden="true">
              <SettingsIcon />
            </span>
          </button>
        ))}
      </section>
      {creating ? (
        <>
          <button
            className="ledger-dialog-scrim"
            type="button"
            aria-label="Close"
            onClick={() => setCreating(false)}
          />
          <form
            className="ledger-dialog ledger-form"
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-member-title"
            onSubmit={(event) => void onCreate(event)}
          >
            <h2 id="create-member-title">Add Team Member</h2>
            <p className="ledger-note">
              The password is generated. Copy it from the next screen and give it to the person.
            </p>
            <label className="ledger-field">
              Email
              <input className="ledger-input" name="email" type="email" required />
            </label>
            <label className="ledger-field">
              Role
              <select className="ledger-select" name="role" defaultValue="clerk">
                <option value="clerk">Clerk</option>
                <option value="admin">Administrator</option>
              </select>
            </label>
            <div className="ledger-actions">
              <button className="ledger-button" type="submit">
                Create account
              </button>
              <button
                className="ledger-button-quiet"
                type="button"
                onClick={() => setCreating(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        </>
      ) : null}
      {issued ? (
        <>
          <button
            className="ledger-dialog-scrim"
            type="button"
            aria-label="Close"
            onClick={() => setIssued(null)}
          />
          <div
            className="ledger-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="issued-title"
          >
            <h2 id="issued-title">Copy the sign-in details</h2>
            <p className="ledger-note">
              This password is shown once. The person enters their own details the first time they
              sign in.
            </p>
            <label className="ledger-field">
              Email
              <input className="ledger-input" readOnly value={issued.email} />
            </label>
            <label className="ledger-field">
              Password
              <input className="ledger-input" readOnly value={issued.password} />
            </label>
            {copied ? <p className="ledger-note">{copied}</p> : null}
            <div className="ledger-actions">
              <button
                className="ledger-button"
                type="button"
                onClick={() => void copyCredentials()}
              >
                Copy
              </button>
              <button className="ledger-button-quiet" type="button" onClick={() => setIssued(null)}>
                Close
              </button>
            </div>
          </div>
        </>
      ) : null}
      {managing ? (
        <SettingsDialog
          person={managing}
          mine={managing.id === account.id}
          draftRole={draftRole}
          message={message}
          onRole={setDraftRole}
          onClose={() => setManaging(null)}
          onSave={() => void saveRole()}
          onToggleActive={() => void toggleActive()}
          onDelete={() => {
            setRemoving(managing);
            setManaging(null);
          }}
        />
      ) : null}
      {removing ? (
        <DeleteDialog
          person={removing}
          onClose={() => setRemoving(null)}
          onDeleted={async () => {
            setRemoving(null);
            setMessage("Account deleted.");
            await refresh();
          }}
        />
      ) : null}
    </>
  );
}

function FilterButton({
  pressed,
  label,
  onClick,
}: {
  pressed: boolean;
  label: string;
  onClick: () => void;
}): ReactElement {
  return (
    <button className="team-filter" type="button" aria-pressed={pressed} onClick={onClick}>
      {label}
    </button>
  );
}

function SettingsDialog({
  person,
  mine,
  draftRole,
  message,
  onRole,
  onClose,
  onSave,
  onToggleActive,
  onDelete,
}: {
  person: Account;
  mine: boolean;
  draftRole: "clerk" | "admin";
  message: string;
  onRole: (role: "clerk" | "admin") => void;
  onClose: () => void;
  onSave: () => void;
  onToggleActive: () => void;
  onDelete: () => void;
}): ReactElement {
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <div
        className="ledger-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="member-settings-title"
      >
        <h2 id="member-settings-title">Manage {person.full_name || person.email}</h2>
        <p className="ledger-note">
          {person.email}
          {person.phone ? ` · ${person.phone}` : ""}
        </p>
        <label className="ledger-field">
          Role
          <select
            className="ledger-select"
            value={draftRole}
            onChange={(event) => onRole(event.target.value === "admin" ? "admin" : "clerk")}
          >
            <option value="clerk">Clerk</option>
            <option value="admin">Administrator</option>
          </select>
        </label>
        <div className="team-settings-row">
          <p className="ledger-note">
            Account · {person.is_active ? "Active" : "Disabled"}
            {mine ? " · This is you" : ""}
          </p>
          {mine ? null : (
            <button className="ledger-button-quiet" type="button" onClick={onToggleActive}>
              {person.is_active ? "Disable" : "Enable"}
            </button>
          )}
        </div>
        {message ? <p className="ledger-alert">{message}</p> : null}
        <div className="team-settings-row">
          {mine ? (
            <span />
          ) : (
            <button className="ledger-button-danger" type="button" onClick={onDelete}>
              Delete account
            </button>
          )}
          <span className="ledger-actions">
            <button className="ledger-button-quiet" type="button" onClick={onClose}>
              Cancel
            </button>
            <button className="ledger-button" type="button" onClick={onSave}>
              Save
            </button>
          </span>
        </div>
      </div>
    </>
  );
}

function PersonPlusIcon(): ReactElement {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <circle cx="6" cy="5" r="2.2" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path
        d="M2.2 13.2c.6-2.2 2-3.4 3.8-3.4s3.2 1.2 3.8 3.4M12 6.2v4.2M9.9 8.3h4.2"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

function DeleteDialog({
  person,
  onClose,
  onDeleted,
}: {
  person: Account;
  onClose: () => void;
  onDeleted: () => Promise<void>;
}): ReactElement {
  const [error, setError] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const pin = String(new FormData(event.currentTarget).get("pin"));
    setError("");
    try {
      await deleteStaff(person.id, pin);
      await onDeleted();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The account was not deleted.");
    }
  }
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <form
        className="ledger-dialog ledger-form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-title"
        onSubmit={(event) => void onSubmit(event)}
      >
        <h2 id="delete-title">Delete {person.full_name || person.email}</h2>
        <p className="ledger-note">
          Enter the security pin. An account that has uploaded invoices cannot be deleted; disable
          it instead.
        </p>
        <label className="ledger-field">
          Security pin
          <input
            className="ledger-input"
            name="pin"
            type="password"
            autoComplete="off"
            inputMode="numeric"
            required
          />
        </label>
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button className="ledger-button-danger" type="submit">
            Delete account
          </button>
          <button className="ledger-button-quiet" type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}
