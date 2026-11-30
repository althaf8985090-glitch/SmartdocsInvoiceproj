import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import { changePassword, updateProfile, type Account } from "../api";
import { DateField } from "../components/DateField";

/**
 * Profile editor for a clerk or an administrator.
 * The email stays the sign-in address. Role is not sent.
 */
export function ProfilePage({ account }: { account: Account }): ReactElement {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [passwordMessage, setPasswordMessage] = useState("");
  async function onProfile(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setMessage("");
    try {
      await updateProfile({
        full_name: String(data.get("full_name")),
        phone: String(data.get("phone")),
        date_of_birth: String(data.get("date_of_birth")),
      });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      setMessage("Profile saved.");
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The profile was not saved.");
    }
  }
  async function onPassword(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setPasswordMessage("");
    try {
      await changePassword(String(data.get("current")), String(data.get("next")));
      form.reset();
      setPasswordMessage("Password saved.");
    } catch (caught) {
      setPasswordMessage(
        caught instanceof Error ? caught.message : "The password was not changed.",
      );
    }
  }
  return (
    <>
      <div className="ledger-split">
        <form className="ledger-panel ledger-form" onSubmit={(event) => void onProfile(event)}>
          <h2>Contact details</h2>
          <label className="ledger-field">
            Name
            <input
              className="ledger-input"
              name="full_name"
              defaultValue={account.full_name}
              required
            />
          </label>
          <label className="ledger-field">
            Phone number
            <input
              className="ledger-input"
              name="phone"
              type="tel"
              defaultValue={account.phone ?? ""}
              required
            />
          </label>
          <label className="ledger-field">
            Date of birth
            <DateField name="date_of_birth" defaultValue={account.date_of_birth ?? ""} required />
          </label>
          <label className="ledger-field">
            Email
            <input className="ledger-input" value={account.email} readOnly />
          </label>
          {message ? (
            <p className={message === "Profile saved." ? "ledger-success" : "ledger-alert"}>
              {message}
            </p>
          ) : null}
          <button className="ledger-button" type="submit">
            Save profile
          </button>
        </form>
        <form className="ledger-panel ledger-form" onSubmit={(event) => void onPassword(event)}>
          <h2>Password</h2>
          <label className="ledger-field">
            Current password
            <input
              className="ledger-input"
              name="current"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          <label className="ledger-field">
            New password
            <input
              className="ledger-input"
              name="next"
              type="password"
              autoComplete="new-password"
              required
            />
          </label>
          {passwordMessage ? (
            <p
              className={passwordMessage === "Password saved." ? "ledger-success" : "ledger-alert"}
            >
              {passwordMessage}
            </p>
          ) : null}
          <button className="ledger-button" type="submit">
            Save password
          </button>
        </form>
      </div>
    </>
  );
}
