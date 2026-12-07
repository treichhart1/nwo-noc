import SupportChannels from "./SupportChannels";
import SupportConversations from "./SupportConversations";
import React, { useEffect, useState } from "react";
import { request } from "./lib/api";

type Ticket = {
  reference: string; created_at: string; issue: string; phone: string;
  address: string; troubleshooting: "attempted" | "skipped"; notes: string;
};
type Queue = { items: Ticket[]; next_offset: number | null };

export default function SupportQueue() {
  const [queue, setQueue] = useState<Queue>();
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [revision, reload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setQueue(undefined);
    request(`/customer-support/tickets?offset=${offset}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setQueue(result); })
      .catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [offset, revision]);

  async function close(reference: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/customer-support/tickets/${encodeURIComponent(reference)}/close`, { method: "POST" });
      setNotice(`${reference} closed.`);
      setOffset(0);
      reload(value => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not close ticket.");
    } finally {
      setBusy(false);
    }
  }

  return <section aria-label="Customer support queue">
    <SupportChannels />
    <SupportConversations />
    <h2>Customer support tickets</h2>
    <button onClick={() => {setError(""); setOffset(0); reload(value => value + 1);}}>Refresh tickets</button>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {!queue && !error && <p>Loading tickets…</p>}
    {queue?.items.length === 0 && <p>No open tickets on this page.</p>}
    {queue?.items.map(ticket => <article key={ticket.reference}>
      <h3>{ticket.issue} · {ticket.reference}</h3>
      <p>{new Date(ticket.created_at).toLocaleString()} · {ticket.address}</p>
      <p>Callback <a href={`tel:${ticket.phone}`}>{ticket.phone}</a></p>
      <p>{ticket.troubleshooting === "attempted" ? "Customer reported continued trouble after the guided checks." : "Customer opened a ticket directly."}</p>
      {ticket.notes && <p>{ticket.notes}</p>}
      <button disabled={busy} onClick={() => void close(ticket.reference)}>Close ticket {ticket.reference}</button>
    </article>)}
    {offset > 0 && <button onClick={() => setOffset(value => Math.max(0, value - 50))}>Previous tickets</button>}
    {queue?.next_offset != null && <button onClick={() => setOffset(queue.next_offset!)}>Next tickets</button>}
  </section>;
}
