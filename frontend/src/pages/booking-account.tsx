import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { RequestState, SignInPrompt } from "@/components/api-common";
import { BookingSummary } from "@/components/events/order-summary";
import { PageState } from "@/components/page-state";
import { api, id, when } from "@/lib/api";
import type { EventDetail, Page } from "@/lib/api";
import type { BookingOrder, Inventory, OwnedTicket } from "@/lib/booking";
import { bookingCents, bookingMoney, ticketLabel } from "@/lib/booking";
import { useAuth } from "@/lib/auth-context";
import { useResource } from "@/lib/use-resource";
import { ListForResale } from "./resale-page";

export function BookingReceiptPage() {
  const auth = useAuth(),
    { orderId } = useParams();
  return (
    <div className="container page-section">
      <Link className="back-link" to="/my-tickets">
        My Tickets &amp; booking history
      </Link>
      {auth.user ? (
        <BookingReceipt key={`${auth.token}:${orderId}`} orderId={orderId} />
      ) : (
        <SignInPrompt />
      )}
    </div>
  );
}
function BookingReceipt({ orderId }: { orderId: string | undefined }) {
  const auth = useAuth();
  const order = useResource(`booking:${orderId}`, (signal) =>
    auth.request<BookingOrder>(`/booking/orders/${id(orderId)}`, { signal }),
  );
  return (
    <>
      <RequestState {...order} />
      {order.data && (
        <ReceiptDetails order={order.data} reload={order.reload} />
      )}
    </>
  );
}
function ReceiptDetails({
  order,
  reload,
}: {
  order: BookingOrder;
  reload: () => void;
}) {
  const auth = useAuth();
  const event = useResource(`receipt-event:${order.event_id}`, (signal) =>
    api<EventDetail>(`/events/${id(order.event_id)}`, { signal }),
  );
  const inventory = useResource(
    `receipt-inventory:${order.event_id}`,
    (signal) =>
      api<Inventory>(`/booking/events/${id(order.event_id)}/inventory`, {
        signal,
      }),
  );
  const [confirming, setConfirming] = useState(false),
    [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  const completed =
    order.status === "completed" && order.payment?.status === "succeeded";
  const title = completed
    ? "Your night is booked."
    : order.status === "failed"
      ? "Payment didn’t go through."
      : order.status === "cancelled"
        ? "Booking cancelled."
        : "Booking is pending.";
  async function cancel() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      await auth.request(`/booking/orders/${order.id}/cancel`, {
        method: "POST",
      });
      setConfirming(false);
      reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  return (
    <>
      <div className="section-heading">
        <div>
          <h1>{title}</h1>
          <p>
            Booking #{order.id} · {order.status} · simulated payment
          </p>
        </div>
      </div>
      {order.status === "failed" && (
        <p role="status">
          No tickets were purchased. Your holds were released. A fresh attempt
          needs a new selection and quote.
        </p>
      )}
      <div className={`booking-layout${completed ? " booking-confirmed" : ""}`}>
        <section className="booking-selection">
          <h2>{event.data?.name ?? `Event ${order.event_id}`}</h2>
          {event.data && (
            <p>
              {when(
                event.data.starts_at,
                event.data.timezone,
                event.data.time_tba,
              )}{" "}
              · {event.data.venue.name}
            </p>
          )}
          <RequestState {...event} />
          <RequestState {...inventory} />
          <ul className="booking-lines">
            {order.items.map((item) => (
              <li key={item.ticket_id}>
                <span>
                  {ticketLabel(inventory.data, item.ticket_id, item.section_id)}
                  <small>
                    {item.resale_id !== null ? "Resale transfer · " : ""}Ticket{" "}
                    {item.ticket_id}
                  </small>
                </span>
                <strong>{bookingMoney(item.price)}</strong>
              </li>
            ))}
          </ul>
          <p className="fine-print">
            Prices above are the recorded order lines, not current provider
            prices. Current ownership is shown in My Tickets.
          </p>
          {completed && <Link to="/my-tickets">View My Tickets</Link>}
          {order.status === "failed" && (
            <Button
              role="link"
              nativeButton={false}
              render={
                <Link
                  to={
                    order.items.some((item) => item.resale_id !== null)
                      ? `/resale?event_id=${order.event_id}`
                      : `/book/events/${order.event_id}`
                  }
                />
              }
            >
              Choose tickets for a fresh attempt
            </Button>
          )}
        </section>
        <BookingSummary
          title="Recorded booking"
          totalCents={bookingCents(order.total_amount)}
        >
          {completed && (
            <p className="booking-receipt-code">
              Booking #{order.id}
              <small>Simulated · not valid for admission</small>
            </p>
          )}
          <dl className="booking-facts">
            <div>
              <dt>Payment</dt>
              <dd>{order.payment?.status ?? "Not recorded"}</dd>
            </div>
            <div>
              <dt>Method</dt>
              <dd>{order.payment?.payment_method ?? "Not recorded"}</dd>
            </div>
            <div>
              <dt>Recorded</dt>
              <dd>{when(order.created_at, "UTC")}</dd>
            </div>
          </dl>
          {error && <p role="alert">{error}</p>}
          {completed && (
            <>
              <p>
                Cancellation is allowed only before the event, while you still
                own every ticket and none has an active resale or hold. The
                server checks these rules.
              </p>
              {confirming ? (
                <div className="booking-actions">
                  <p>
                    Cancel all tickets in this booking? This preserves history
                    and does not restock tickets or issue refunds.
                  </p>
                  <Button disabled={pending} onClick={cancel}>
                    {pending ? "Cancelling…" : "Confirm cancellation"}
                  </Button>
                  <Button
                    variant="outline"
                    disabled={pending}
                    onClick={() => setConfirming(false)}
                  >
                    Keep booking
                  </Button>
                </div>
              ) : (
                <Button variant="outline" onClick={() => setConfirming(true)}>
                  Cancel booking
                </Button>
              )}
            </>
          )}
          {order.status === "cancelled" && (
            <p>
              These tickets remain cancelled. The original simulated payment is
              preserved in history; no refund or restock is implied.
            </p>
          )}
          <Link to={`/book/events/${order.event_id}`}>
            Start another selection
          </Link>
        </BookingSummary>
      </div>
    </>
  );
}

export function MyTicketsPage() {
  const auth = useAuth();
  return (
    <div className="container page-section">
      <div className="section-heading">
        <div>
          <h1>Your nights, lined up.</h1>
          <p>My Tickets · local simulated bookings, saved to your account.</p>
        </div>
      </div>
      {auth.user ? <TicketHistory key={auth.token} /> : <SignInPrompt />}
    </div>
  );
}
function TicketHistory() {
  const auth = useAuth();
  const [ticketOffset, setTicketOffset] = useState(0),
    [orderOffset, setOrderOffset] = useState(0);
  const tickets = useResource(`tickets:${ticketOffset}`, (signal) =>
    auth.request<Page<OwnedTicket>>(
      `/booking/tickets?limit=20&offset=${ticketOffset}`,
      { signal },
    ),
  );
  const orders = useResource(`bookings:${orderOffset}`, (signal) =>
    auth.request<Page<BookingOrder>>(
      `/booking/orders?limit=20&offset=${orderOffset}`,
      { signal },
    ),
  );
  return (
    <>
      <section aria-labelledby="owned-tickets-heading">
        <h2 id="owned-tickets-heading">My Tickets</h2>
        <Link to="/resale/mine">Manage resale listings</Link>
        <RequestState {...tickets} />
        {tickets.data?.items.length === 0 && (
          <PageState
            title="Your next night starts here."
            description="Completed local bookings appear here. Saved events and legacy selection orders are separate."
            action={
              <Button role="link" nativeButton={false} render={<Link to="/" />}>
                Explore events
              </Button>
            }
          />
        )}
        <div className="booking-ticket-grid">
          {tickets.data?.items.map((ticket) => {
            const purchase = orders.data?.items.find(
              (order) =>
                ["completed", "cancelled"].includes(order.status) &&
                order.items.some((item) => item.ticket_id === ticket.id),
            );
            const line = purchase?.items.find(
              (item) => item.ticket_id === ticket.id,
            );
            return (
              <article className="owned-ticket" key={ticket.id}>
                <p className="fine-print">
                  Ticket #{ticket.id} ·{" "}
                  {ticket.status === "sold" ? "Owned" : "Cancelled"}
                </p>
                <h3>{ticket.event_name}</h3>
                <p>{when(ticket.starts_at, ticket.timezone)}</p>
                <p>{ticket.venue_name}</p>
                <p>
                  {ticket.section_name} ·{" "}
                  {ticket.seat_id === null
                    ? "General admission"
                    : `Row ${ticket.row_number} · Seat ${ticket.seat_number}`}
                </p>
                {purchase && line ? (
                  <p>
                    {bookingMoney(line.price)} recorded · payment{" "}
                    {purchase.payment?.status ?? "unknown"}
                    <br />
                    <Link to={`/bookings/${purchase.id}`}>
                      View booking #{purchase.id}
                    </Link>
                  </p>
                ) : (
                  <a href="#booking-history">
                    Recorded prices and payments in booking history
                  </a>
                )}
                <ListForResale ticket={ticket} />
              </article>
            );
          })}
        </div>
        {tickets.data && (
          <BookingPagination
            total={tickets.data.total}
            offset={ticketOffset}
            change={setTicketOffset}
            label="Tickets"
          />
        )}
      </section>
      <section
        id="booking-history"
        className="booking-history"
        aria-labelledby="booking-history-heading"
      >
        <h2 id="booking-history-heading">Booking history</h2>
        <p>
          Stored local orders and simulated payment results. Earlier price
          selections are listed under Orders.
        </p>
        <RequestState {...orders} />
        {orders.data?.items.length === 0 && <p>No local booking orders yet.</p>}
        <ul className="booking-lines">
          {orders.data?.items.map((order) => (
            <li key={order.id}>
              <span>
                <Link to={`/bookings/${order.id}`}>Booking #{order.id}</Link>
                <small>
                  {order.items.length} tickets · {order.status} · payment{" "}
                  {order.payment?.status ?? "not recorded"}
                </small>
              </span>
              <strong>{bookingMoney(order.total_amount)}</strong>
            </li>
          ))}
        </ul>
        {orders.data && (
          <BookingPagination
            total={orders.data.total}
            offset={orderOffset}
            change={setOrderOffset}
            label="Bookings"
          />
        )}
      </section>
    </>
  );
}
function BookingPagination({
  total,
  offset,
  change,
  label,
}: {
  total: number;
  offset: number;
  change: (offset: number) => void;
  label: string;
}) {
  return (
    <nav className="pagination" aria-label={`${label} pages`}>
      <Button
        variant="outline"
        disabled={offset === 0}
        onClick={() => change(Math.max(0, offset - 20))}
      >
        Previous {label.toLowerCase()}
      </Button>
      <span>Page {Math.floor(offset / 20) + 1}</span>
      <Button
        variant="outline"
        disabled={offset + 20 >= total}
        onClick={() => change(offset + 20)}
      >
        Next {label.toLowerCase()}
      </Button>
    </nav>
  );
}
