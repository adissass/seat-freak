import { useRef, useState } from "react";
import type { InputHTMLAttributes } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { RequestState, SignInPrompt } from "@/components/api-common";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { PageState } from "@/components/page-state";
import { useAuth } from "@/lib/auth-context";
import { useResource } from "@/lib/use-resource";
import type { Page } from "@/lib/api";
import { when } from "@/lib/api";
import { bookingMoney } from "@/lib/booking";

const base = "/admin/booking";
type Venue = {
  id: number;
  name: string;
  city: string;
  address: string | null;
  capacity: number | null;
};
type Section = {
  id: number;
  name: string;
  section_type: "assigned" | "ga";
  capacity: number;
};
type Seat = { id: number; row_number: string; seat_number: string };
type Event = {
  id: number;
  name: string;
  venue_id: number;
  starts_at: string;
  timezone: string | null;
  event_type: string | null;
  max_tickets_per_user: number | null;
  resale_enabled: boolean | null;
  booking_enabled: boolean;
};
type Screening = {
  id: number;
  title: string;
  theater_id: number;
  theater_name: string;
  venue_id: number | null;
  event_id: number | null;
  starts_at: string;
};
type Allocation = { section_id: number; price: string };
type Report = {
  event_id: number;
  completed_primary_orders: number;
  completed_resale_orders: number;
  primary_amount: string;
  resale_amount: string;
  failed_orders: number;
  cancelled_orders: number;
  pending_orders: number;
};
type FormField = { name: string; label: string; options?: string[] } & Pick<
  InputHTMLAttributes<HTMLInputElement>,
  "type" | "min" | "max" | "step" | "maxLength" | "defaultValue"
>;

// Shared only by the small configuration forms; payload conversion stays at each caller.
function AdminForm({
  title,
  fields,
  save,
  disabled = false,
}: {
  title: string;
  fields: FormField[];
  save: (values: Record<string, string>) => Promise<void>;
  disabled?: boolean;
}) {
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  return (
    <form
      className="admin-form"
      aria-label={title}
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy.current) return;
        busy.current = true;
        setPending(true);
        setError("");
        const values = Object.fromEntries(
          new FormData(e.currentTarget).entries(),
        ) as Record<string, string>;
        try {
          await save(values);
        } catch (e) {
          setError((e as Error).message);
        } finally {
          busy.current = false;
          setPending(false);
        }
      }}
    >
      <fieldset disabled={disabled || pending}>
        <legend>{title}</legend>
        <FieldGroup className="admin-fields">
          {fields.map(({ name, label, options, ...props }) => (
            <Field key={name}>
              <FieldLabel htmlFor={`${title}-${name}`}>{label}</FieldLabel>
              {options ? (
                <NativeSelect
                  className="w-full"
                  id={`${title}-${name}`}
                  name={name}
                  required
                  defaultValue={props.defaultValue}
                >
                  {options.map((option) => (
                    <NativeSelectOption key={option}>
                      {option}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              ) : (
                <Input
                  id={`${title}-${name}`}
                  name={name}
                  required
                  {...props}
                />
              )}
            </Field>
          ))}
        </FieldGroup>
        <Button type="submit" disabled={pending}>
          {pending ? "Saving…" : title}
        </Button>
      </fieldset>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

function useAdminPage<T>(path: string, revision = 0) {
  const auth = useAuth(),
    [offset, setOffset] = useState(0);
  const result = useResource(
    `${auth.token}:${path}:${offset}:${revision}`,
    (signal) =>
      auth.request<Page<T>>(
        `${base}${path}${path.includes("?") ? "&" : "?"}limit=20&offset=${offset}`,
        { signal },
      ),
  );
  return { ...result, offset, setOffset };
}
function Pages({
  resource,
  label,
}: {
  resource: {
    data?: { total: number };
    offset: number;
    setOffset: (offset: number) => void;
  };
  label: string;
}) {
  if (!resource.data || resource.data.total <= 20) return null;
  return (
    <nav className="pagination" aria-label={`${label} pages`}>
      <Button
        variant="outline"
        disabled={!resource.offset}
        onClick={() => resource.setOffset(Math.max(0, resource.offset - 20))}
      >
        Previous {label}
      </Button>
      <span>
        {resource.offset + 1}–
        {Math.min(resource.offset + 20, resource.data.total)} of{" "}
        {resource.data.total}
      </span>
      <Button
        variant="outline"
        disabled={resource.offset + 20 >= resource.data.total}
        onClick={() => resource.setOffset(resource.offset + 20)}
      >
        Next {label}
      </Button>
    </nav>
  );
}
function Records<T extends { id: number }>({
  path,
  label,
  selected,
  choose,
  describe,
  revision = 0,
}: {
  path: string;
  label: string;
  selected?: number;
  choose: (row: T | null) => void;
  describe: (row: T) => string;
  revision?: number;
}) {
  const resource = useAdminPage<T>(path, revision);
  return (
    <section className="admin-records" aria-label={label}>
      <div className="inline-action">
        <Button variant="outline" onClick={() => choose(null)}>
          New {label}
        </Button>
        <Button variant="outline" onClick={resource.reload}>
          Refresh {label}
        </Button>
      </div>
      <RequestState {...resource} />
      {resource.data?.items.length === 0 && (
        <p role="status">No {label} yet. Create one below.</p>
      )}
      <ul>
        {resource.data?.items.map((row) => (
          <li key={row.id}>
            <Button
              variant="outline"
              aria-pressed={selected === row.id}
              onClick={() => choose(row)}
            >
              {describe(row)}
            </Button>
          </li>
        ))}
      </ul>
      <Pages resource={resource} label={label} />
    </section>
  );
}

export function BookingAdminPage() {
  const auth = useAuth();
  return (
    <div className="container page-section booking-admin">
      <div className="section-heading">
        <div>
          <h1>Set the stage.</h1>
          <p>
            Configure local admission and review simulated booking activity.
          </p>
        </div>
      </div>
      {!auth.user ? (
        <SignInPrompt description="Sign in with an administrator account to configure bookings." />
      ) : !auth.user.is_admin ? (
        <PageState
          title="Admin access required."
          description="Your account cannot configure inventory or view restricted reports."
        />
      ) : (
        <AdminWorkspace key={auth.user.id} />
      )}
    </div>
  );
}
function AdminWorkspace() {
  const [tab, setTab] = useState("Layouts");
  return (
    <>
      <nav className="admin-tabs" aria-label="Booking administration">
        {["Layouts", "Events", "Reports"].map((name) => (
          <Button
            key={name}
            variant={tab === name ? "default" : "outline"}
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
          >
            {name}
          </Button>
        ))}
      </nav>
      <p className="admin-policy">
        Drafts are editable. Issued inventory freezes event details, layout,
        prices and screening links. Create a new event or layout for changes;
        existing holds and order history stay intact. Generated stock is limited
        to 1,000 tickets per event.
      </p>
      {tab === "Layouts" ? (
        <Layouts />
      ) : tab === "Events" ? (
        <Events />
      ) : (
        <Reports />
      )}
    </>
  );
}
function Layouts() {
  const auth = useAuth(),
    [venue, setVenue] = useState<Venue | null>(null),
    [revision, setRevision] = useState(0);
  return (
    <>
      <h2>Venues & layouts</h2>
      <Records<Venue>
        path="/venues"
        label="venue"
        selected={venue?.id}
        choose={setVenue}
        describe={(v) => `${v.name} · ${v.city} · #${v.id}`}
        revision={revision}
      />
      <AdminForm
        key={JSON.stringify(venue)}
        title={venue ? "Save venue" : "Create venue"}
        fields={[
          {
            name: "name",
            label: "Venue name",
            maxLength: 200,
            defaultValue: venue?.name,
          },
          {
            name: "address",
            label: "Street address",
            maxLength: 200,
            defaultValue: venue?.address ?? "",
          },
          {
            name: "city",
            label: "City",
            maxLength: 100,
            defaultValue: venue?.city,
          },
          {
            name: "capacity",
            label: "Venue capacity",
            type: "number",
            min: 1,
            max: 2147483647,
            defaultValue: venue?.capacity ?? "",
          },
        ]}
        save={async (v) => {
          setVenue(
            await auth.request(`${base}/venues${venue ? `/${venue.id}` : ""}`, {
              method: venue ? "PATCH" : "POST",
              body: { ...v, capacity: Number(v.capacity) },
            }),
          );
          setRevision((r) => r + 1);
        }}
      />
      {venue && <Sections key={venue.id} venue={venue} />}
    </>
  );
}
function Sections({ venue }: { venue: Venue }) {
  const auth = useAuth(),
    [section, setSection] = useState<Section | null>(null),
    [revision, setRevision] = useState(0);
  return (
    <section className="admin-section">
      <h3>Sections at {venue.name}</h3>
      <Records<Section>
        path={`/venues/${venue.id}/sections`}
        label="section"
        selected={section?.id}
        choose={setSection}
        describe={(s) =>
          `${s.name} · ${s.section_type === "ga" ? "General admission" : "Assigned"} · ${s.capacity} places · #${s.id}`
        }
        revision={revision}
      />
      <AdminForm
        key={JSON.stringify(section)}
        title={section ? "Save section" : "Create section"}
        fields={[
          {
            name: "name",
            label: "Section name",
            maxLength: 100,
            defaultValue: section?.name,
          },
          {
            name: "section_type",
            label: "Admission type",
            options: ["assigned", "ga"],
            defaultValue: section?.section_type,
          },
          {
            name: "capacity",
            label: "Section capacity",
            type: "number",
            min: 1,
            max: venue.capacity ?? 2147483647,
            defaultValue: section?.capacity,
          },
        ]}
        save={async (v) => {
          setSection(
            await auth.request(
              section
                ? `${base}/sections/${section.id}`
                : `${base}/venues/${venue.id}/sections`,
              {
                method: section ? "PATCH" : "POST",
                body: { ...v, capacity: Number(v.capacity) },
              },
            ),
          );
          setRevision((r) => r + 1);
        }}
      />
      {section?.section_type === "assigned" && (
        <Seats key={section.id} section={section} />
      )}
    </section>
  );
}
function Seats({ section }: { section: Section }) {
  const auth = useAuth(),
    [seat, setSeat] = useState<Seat | null>(null),
    [revision, setRevision] = useState(0);
  return (
    <section className="admin-section">
      <h3>Seat labels · {section.name}</h3>
      <p>
        Add exactly {section.capacity} seats before publishing. GA sections
        generate quantity stock without seat labels.
      </p>
      <Records<Seat>
        path={`/sections/${section.id}/seats`}
        label="seat"
        selected={seat?.id}
        choose={setSeat}
        describe={(s) => `Row ${s.row_number} · Seat ${s.seat_number}`}
        revision={revision}
      />
      <AdminForm
        key={JSON.stringify(seat)}
        title={seat ? "Save seat" : "Add seat"}
        fields={[
          {
            name: "row_number",
            label: "Row label",
            maxLength: 10,
            defaultValue: seat?.row_number,
          },
          {
            name: "seat_number",
            label: "Seat label",
            maxLength: 10,
            defaultValue: seat?.seat_number,
          },
        ]}
        save={async (v) => {
          await auth.request(
            seat
              ? `${base}/seats/${seat.id}`
              : `${base}/sections/${section.id}/seats`,
            { method: seat ? "PATCH" : "POST", body: v },
          );
          setSeat(null);
          setRevision((r) => r + 1);
        }}
      />
    </section>
  );
}
function localTime(value?: string) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
function Events() {
  const auth = useAuth(),
    [event, setEvent] = useState<Event | null>(null),
    [revision, setRevision] = useState(0);
  return (
    <>
      <h2>Event configuration</h2>
      <Records<Event>
        path="/events"
        label="event"
        selected={event?.id}
        choose={setEvent}
        describe={(e) =>
          `${e.name} · ${e.booking_enabled ? "Published" : "Draft"} · #${e.id}`
        }
        revision={revision}
      />
      <p>
        Use a venue ID from Layouts. Imported events remain discovery-only until
        configured and published.
      </p>
      <AdminForm
        key={JSON.stringify(event)}
        title={event ? "Save event" : "Create event"}
        disabled={event?.booking_enabled}
        fields={[
          {
            name: "name",
            label: "Event name",
            maxLength: 300,
            defaultValue: event?.name,
          },
          {
            name: "venue_id",
            label: "Venue ID",
            type: "number",
            min: 1,
            step: 1,
            defaultValue: event?.venue_id,
          },
          {
            name: "event_type",
            label: "Event type",
            options: ["concert", "sports", "movie"],
            defaultValue: event?.event_type ?? "concert",
          },
          {
            name: "starts_at",
            label: "Start time (your local time)",
            type: "datetime-local",
            defaultValue: localTime(event?.starts_at),
          },
          {
            name: "timezone",
            label: "Display timezone (IANA)",
            defaultValue:
              event?.timezone ??
              Intl.DateTimeFormat().resolvedOptions().timeZone,
            maxLength: 64,
          },
          {
            name: "max_tickets_per_user",
            label: "Ticket limit per user",
            type: "number",
            min: 1,
            max: 2147483647,
            defaultValue: event?.max_tickets_per_user ?? 4,
          },
          {
            name: "resale_enabled",
            label: "Allow resale",
            options: ["false", "true"],
            defaultValue: String(event?.resale_enabled ?? false),
          },
        ]}
        save={async (v) => {
          setEvent(
            await auth.request(`${base}/events${event ? `/${event.id}` : ""}`, {
              method: event ? "PATCH" : "POST",
              body: {
                ...v,
                venue_id: Number(v.venue_id),
                max_tickets_per_user: Number(v.max_tickets_per_user),
                resale_enabled: v.resale_enabled === "true",
                starts_at: new Date(v.starts_at).toISOString(),
              },
            }),
          );
          setRevision((r) => r + 1);
        }}
      />
      {event && (
        <EventInventory
          key={event.id}
          event={event}
          updated={(row) => {
            setEvent(row);
            setRevision((r) => r + 1);
          }}
        />
      )}
    </>
  );
}
function EventInventory({
  event,
  updated,
}: {
  event: Event;
  updated: (event: Event) => void;
}) {
  const auth = useAuth(),
    allocations = useAdminPage<Allocation>(`/events/${event.id}/sections`),
    sections = useAdminPage<Section>(`/venues/${event.venue_id}/sections`);
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  return (
    <section className="admin-section">
      <h3>Admission · {event.name}</h3>
      <p>
        Venue #{event.venue_id} · {when(event.starts_at, event.timezone)} ·{" "}
        {event.booking_enabled
          ? "Published: inventory is ready for booking."
          : "Draft: allocate sections and review prices before publishing."}
      </p>
      <RequestState {...sections} />
      <ul>
        {sections.data?.items.map((s) => (
          <li key={s.id}>
            {s.name} · {s.capacity} places · Section #{s.id}
          </li>
        ))}
      </ul>
      <Pages resource={sections} label="available sections" />
      <RequestState {...allocations} />
      <ul className="admin-allocations">
        {allocations.data?.items.map((a) => (
          <li key={a.section_id}>
            Section #{a.section_id} · {bookingMoney(a.price)} per ticket
          </li>
        ))}
      </ul>
      <Pages resource={allocations} label="allocations" />
      {!allocations.loading && allocations.data?.total === 0 && (
        <p role="status">No sections allocated yet.</p>
      )}
      <AdminForm
        title="Allocate section"
        disabled={event.booking_enabled}
        fields={[
          {
            name: "section_id",
            label: "Section ID",
            type: "number",
            min: 1,
            step: 1,
          },
          {
            name: "price",
            label: "Unit price (USD)",
            type: "number",
            min: 0,
            max: 99999999.99,
            step: "0.01",
          },
        ]}
        save={async (v) => {
          await auth.request(`${base}/events/${event.id}/sections`, {
            method: "PUT",
            body: { section_id: Number(v.section_id), price: v.price },
          });
          allocations.reload();
        }}
      />
      {event.event_type === "movie" && (
        <Screenings key={event.venue_id} event={event} />
      )}
      {error && <p role="alert">{error}</p>}
      <div className="inline-action">
        <Button
          disabled={pending || event.booking_enabled}
          onClick={async () => {
            if (busy.current) return;
            busy.current = true;
            setPending(true);
            setError("");
            try {
              updated(
                await auth.request(`${base}/events/${event.id}/publish`, {
                  method: "POST",
                }),
              );
            } catch (e) {
              setError((e as Error).message);
            } finally {
              busy.current = false;
              setPending(false);
            }
          }}
        >
          {event.booking_enabled
            ? "Inventory published"
            : pending
              ? "Publishing…"
              : "Publish inventory"}
        </Button>
        {event.booking_enabled && (
          <Link to={`/book/events/${event.id}`}>View booking inventory</Link>
        )}
      </div>
    </section>
  );
}
function Screenings({ event }: { event: Event }) {
  const auth = useAuth(),
    [selected, setSelected] = useState<Screening | null>(null),
    [revision, setRevision] = useState(0);
  return (
    <section className="admin-section">
      <h3>Link a movie screening</h3>
      <p>
        Select a screening. Its exact start time and mapped venue must match
        this movie event before publishing. Theater venue mappings are fixed
        once saved.
      </p>
      <Records<Screening>
        path="/screenings"
        label="screening"
        selected={selected?.id}
        choose={setSelected}
        describe={(s) =>
          `${s.title} · ${s.theater_name} · ${when(s.starts_at, "UTC")} · ${s.event_id ? `Event #${s.event_id}` : "Unlinked"} · Screening #${s.id}`
        }
        revision={revision}
      />
      {selected && (
        <>
          <p>
            Theater #{selected.theater_id} · Venue{" "}
            {selected.venue_id ?? "not mapped"} · Screening #{selected.id}
          </p>
          <AdminForm
            key={`venue:${selected.id}`}
            title="Map theater to venue"
            disabled={event.booking_enabled}
            fields={[
              {
                name: "venue_id",
                label: "Theater venue ID",
                type: "number",
                min: 1,
                defaultValue: event.venue_id,
              },
            ]}
            save={async (v) => {
              await auth.request(
                `${base}/theaters/${selected.theater_id}/venue`,
                { method: "PUT", body: { venue_id: Number(v.venue_id) } },
              );
              setSelected({ ...selected, venue_id: Number(v.venue_id) });
              setRevision((r) => r + 1);
            }}
          />
          <AdminForm
            key={`event:${selected.id}`}
            title="Link screening"
            disabled={event.booking_enabled}
            fields={[
              {
                name: "event_id",
                label: "Booking event ID",
                type: "number",
                min: 1,
                defaultValue: event.id,
              },
            ]}
            save={async (v) => {
              await auth.request(`${base}/showtimes/${selected.id}/event`, {
                method: "PUT",
                body: { event_id: Number(v.event_id) },
              });
              setSelected({ ...selected, event_id: Number(v.event_id) });
              setRevision((r) => r + 1);
            }}
          />
        </>
      )}
    </section>
  );
}
function Reports() {
  const today = new Date().toISOString().slice(0, 10),
    tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  const [range, setRange] = useState({ start: today, end: tomorrow });
  return (
    <>
      <h2>Sales & resale reports</h2>
      <p>
        UTC order creation dates: start inclusive, end exclusive. Counts reflect
        current recorded order status; completed primary and resale amounts use
        stored transaction totals. Cancelled amounts are excluded. These are
        simulated transactions, not revenue or refunds.
      </p>
      <AdminForm
        title="Run report"
        fields={[
          {
            name: "start",
            label: "From date (UTC)",
            type: "date",
            defaultValue: range.start,
          },
          {
            name: "end",
            label: "Until date (UTC, excluded)",
            type: "date",
            defaultValue: range.end,
          },
        ]}
        save={async (v) => {
          if (v.end <= v.start)
            throw new Error("Until date must be after From date.");
          setRange({ start: v.start, end: v.end });
        }}
      />
      <ReportRows
        key={`${range.start}:${range.end}`}
        start={range.start}
        end={range.end}
      />
    </>
  );
}
function ReportRows({ start, end }: { start: string; end: string }) {
  const resource = useAdminPage<Report>(
    `/reports?start=${start}T00:00:00Z&end=${end}T00:00:00Z`,
  );
  return (
    <>
      <RequestState {...resource} />
      {resource.data?.total === 0 && (
        <p role="status">No booking orders in this date range.</p>
      )}
      {!!resource.data?.items.length && (
        <div
          className="admin-table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Booking report table"
        >
          <table className="admin-table">
            <caption>Recorded booking activity · USD</caption>
            <thead>
              <tr>
                <th scope="col">Event</th>
                <th scope="col">Primary orders / amount</th>
                <th scope="col">Resale orders / amount</th>
                <th scope="col">Failed</th>
                <th scope="col">Cancelled</th>
                <th scope="col">Pending</th>
              </tr>
            </thead>
            <tbody>
              {resource.data.items.map((r) => (
                <tr key={r.event_id}>
                  <th scope="row">
                    <Link to={`/events/${r.event_id}`}>
                      Event #{r.event_id}
                    </Link>
                  </th>
                  <td>
                    {r.completed_primary_orders} /{" "}
                    {bookingMoney(r.primary_amount)}
                  </td>
                  <td>
                    {r.completed_resale_orders} /{" "}
                    {bookingMoney(r.resale_amount)}
                  </td>
                  <td>{r.failed_orders}</td>
                  <td>{r.cancelled_orders}</td>
                  <td>{r.pending_orders}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pages resource={resource} label="report rows" />
    </>
  );
}
