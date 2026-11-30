import { useEffect, useId, useRef, useState, type ReactElement } from "react";

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const WEEKDAYS = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];
const FIRST_YEAR = 1920;

type CalendarPanel = "day" | "month" | "year";

/**
 * Date control. The value is YYYY-MM-DD. Day, month, and year sit in that
 * order. Choosing one shows that list in the calendar body. A date of birth
 * cannot be in the future. An invoice date can.
 */
export function DateField({
  name,
  defaultValue = "",
  required = false,
  value: controlledValue,
  onValue,
  allowFuture = false,
}: {
  name?: string;
  defaultValue?: string;
  required?: boolean;
  value?: string;
  onValue?: (value: string) => void;
  allowFuture?: boolean;
}): ReactElement {
  const controlled = onValue !== undefined;
  const parsed = parseIso(controlled ? (controlledValue ?? "") : defaultValue);
  const today = startOfToday();
  const [internal, setInternal] = useState(parsed ? toIso(parsed) : "");
  const value = controlled
    ? parseIso(controlledValue ?? "")
      ? (controlledValue ?? "")
      : ""
    : internal;
  function setValue(next: string): void {
    if (onValue) {
      onValue(next);
      return;
    }
    setInternal(next);
  }
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(() => parsed ?? today);
  const [panel, setPanel] = useState<CalendarPanel>("day");
  const [place, setPlace] = useState({ top: 0, left: 0 });
  const rootRef = useRef<HTMLDivElement>(null);
  const yearListRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const shown = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const selected = parseIso(value);
  const chosenDay = selected?.getDate() ?? cursor.getDate();

  useEffect(() => {
    if (!open) {
      return;
    }
    function onPointer(event: MouseEvent): void {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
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

  useEffect(() => {
    if (!open || panel !== "year") {
      return;
    }
    yearListRef.current
      ?.querySelector("[data-selected='true']")
      ?.scrollIntoView({ block: "center" });
  }, [open, panel]);

  function openCalendar(): void {
    const rect = rootRef.current?.getBoundingClientRect();
    if (rect) {
      const width = 312;
      const height = 340;
      const left = Math.min(Math.max(8, rect.left), window.innerWidth - width - 8);
      const below = rect.bottom + 6;
      const top =
        below + height > window.innerHeight - 8 ? Math.max(8, rect.top - height - 6) : below;
      setPlace({ top, left });
    }
    setCursor(parseIso(value) ?? today);
    setPanel("day");
    setOpen(true);
  }

  function choose(date: Date, close: boolean): void {
    if (!allowFuture && date > today) {
      return;
    }
    setCursor(date);
    setValue(toIso(date));
    if (close) {
      setOpen(false);
    }
  }

  function chooseParts(day: number, month: number, year: number): void {
    const last = new Date(year, month + 1, 0).getDate();
    choose(new Date(year, month, Math.min(day, last)), false);
  }

  const days = monthGrid(shown);
  return (
    <div className="ledger-date" ref={rootRef}>
      {name ? <input type="hidden" name={name} value={value} /> : null}
      <div className="ledger-date-control">
        <input
          className="ledger-input"
          value={value ? formatDisplay(value) : ""}
          placeholder="dd-mm-yyyy"
          required={required}
          readOnly
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => (open ? setOpen(false) : openCalendar())}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              if (open) {
                setOpen(false);
              } else {
                openCalendar();
              }
            }
          }}
        />
        <CalendarIcon />
      </div>
      {open ? (
        <div
          className="ledger-calendar"
          id={panelId}
          role="dialog"
          aria-label="Choose a date"
          style={{ top: place.top, left: place.left }}
        >
          <div className="ledger-calendar-controls">
            <button type="button" aria-pressed={panel === "day"} onClick={() => setPanel("day")}>
              {Math.min(chosenDay, daysInMonth(shown.getFullYear(), shown.getMonth()))}
            </button>
            <button
              type="button"
              aria-pressed={panel === "month"}
              onClick={() => setPanel("month")}
            >
              {MONTHS[shown.getMonth()]}
            </button>
            <button type="button" aria-pressed={panel === "year"} onClick={() => setPanel("year")}>
              {shown.getFullYear()}
            </button>
          </div>
          {panel === "day" ? (
            <>
              <div className="ledger-calendar-week" aria-hidden="true">
                {WEEKDAYS.map((day) => (
                  <span key={day}>{day}</span>
                ))}
              </div>
              <div className="ledger-calendar-grid">
                {days.map((date) => {
                  const iso = toIso(date);
                  const future = !allowFuture && date > today;
                  const inMonth = date.getMonth() === shown.getMonth();
                  return (
                    <button
                      key={iso}
                      className="ledger-calendar-day"
                      type="button"
                      disabled={future}
                      data-outside={inMonth ? "false" : "true"}
                      data-selected={iso === value ? "true" : "false"}
                      data-today={iso === toIso(today) ? "true" : "false"}
                      onClick={() => choose(date, true)}
                    >
                      {date.getDate()}
                    </button>
                  );
                })}
              </div>
            </>
          ) : null}
          {panel === "month" ? (
            <div className="ledger-calendar-months">
              {MONTHS.map((month, index) => {
                const future =
                  !allowFuture &&
                  shown.getFullYear() === today.getFullYear() &&
                  index > today.getMonth();
                return (
                  <button
                    key={month}
                    className="ledger-calendar-choice"
                    type="button"
                    disabled={future}
                    data-selected={index === shown.getMonth() ? "true" : "false"}
                    onClick={() => {
                      chooseParts(chosenDay, index, shown.getFullYear());
                      setPanel("day");
                    }}
                  >
                    {month}
                  </button>
                );
              })}
            </div>
          ) : null}
          {panel === "year" ? (
            <div className="ledger-calendar-years" ref={yearListRef}>
              {yearOptions(allowFuture ? today.getFullYear() + 5 : today.getFullYear()).map(
                (year) => (
                  <button
                    key={year}
                    className="ledger-calendar-choice"
                    type="button"
                    data-selected={year === shown.getFullYear() ? "true" : "false"}
                    onClick={() => {
                      chooseParts(chosenDay, shown.getMonth(), year);
                      setPanel("day");
                    }}
                  >
                    {year}
                  </button>
                ),
              )}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function daysInMonth(year: number, month: number): number {
  return new Date(year, month + 1, 0).getDate();
}

function yearOptions(currentYear: number): number[] {
  return Array.from({ length: currentYear - FIRST_YEAR + 1 }, (_, index) => currentYear - index);
}

function monthGrid(monthStart: Date): Date[] {
  const start = new Date(monthStart);
  start.setDate(1 - start.getDay());
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    return date;
  });
}

function startOfToday(): Date {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

function parseIso(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) {
    return null;
  }
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return Number.isNaN(date.getTime()) ? null : date;
}

function toIso(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function formatDisplay(value: string): string {
  const date = parseIso(value);
  if (!date) {
    return "";
  }
  const day = String(date.getDate()).padStart(2, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${day}-${month}-${date.getFullYear()}`;
}

function CalendarIcon(): ReactElement {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <rect
        x="2"
        y="3"
        width="12"
        height="11"
        rx="1.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
      />
      <path
        d="M2 6.5h12M5 1.8v2.4M11 1.8v2.4"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}
