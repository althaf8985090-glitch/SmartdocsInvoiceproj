import { useState, type FormEvent, type ReactElement } from "react";

import { changePassword, setupAccount } from "../api";
import { DateField } from "../components/DateField";
import { PageHeading } from "../components/Chrome";

/**
 * First sign-in for a generated account. The form is shown once.
 */
export function AccountSetup({ onDone }: { onDone: () => void }): ReactElement {
  const [message, setMessage] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      await setupAccount({
        full_name: String(data.get("full_name")),
        phone: String(data.get("phone")),
        date_of_birth: String(data.get("date_of_birth")),
        password: String(data.get("password")),
        confirm_password: String(data.get("confirm_password")),
      });
      onDone();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The account was not set up.");
    }
  }
  return (
    <div className="ledger-gate">
      <PageHeading
        title="Set up your account"
        lead="Enter your details once. This form is not shown again after you continue."
      />
      <form className="ledger-panel ledger-form" onSubmit={(event) => void onSubmit(event)}>
        <label className="ledger-field">
          Name
          <input className="ledger-input" name="full_name" required />
        </label>
        <label className="ledger-field">
          Phone number
          <input className="ledger-input" name="phone" type="tel" required />
        </label>
        <label className="ledger-field">
          Date of birth
          <DateField name="date_of_birth" required />
        </label>
        <label className="ledger-field">
          Password
          <input className="ledger-input" name="password" type="password" required />
        </label>
        <label className="ledger-field">
          Confirm password
          <input className="ledger-input" name="confirm_password" type="password" required />
        </label>
        {message ? <p className="ledger-alert">{message}</p> : null}
        <button className="ledger-button" type="submit">
          Continue
        </button>
      </form>
    </div>
  );
}

/**
 * Temporary-password replacement. Invoice work stays closed until this succeeds.
 */
export function PasswordChange({ onDone }: { onDone: () => void }): ReactElement {
  const [message, setMessage] = useState("");
  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      await changePassword(String(data.get("current")), String(data.get("next")));
      onDone();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "The password was not changed.");
    }
  }
  return (
    <div className="ledger-gate">
      <PageHeading
        title="Change your password"
        lead="This account cannot upload or approve until the password is changed."
      />
      <form className="ledger-panel ledger-form" onSubmit={(event) => void onSubmit(event)}>
        <label className="ledger-field">
          Current password
          <input className="ledger-input" name="current" type="password" required />
        </label>
        <label className="ledger-field">
          New password
          <input className="ledger-input" name="next" type="password" required />
        </label>
        {message ? <p className="ledger-alert">{message}</p> : null}
        <button className="ledger-button" type="submit">
          Save password
        </button>
      </form>
    </div>
  );
}
