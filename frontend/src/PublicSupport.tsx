import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Activity, CircleHelp, Gauge, RadioTower, Ticket, WifiOff } from "lucide-react";
import "./support.css";

type Config = { csrf_token: string; site_key: string | null; fixture_mode: boolean };
const guidance = {
  "No internet": "Unplug your indoor router and the power injector that powers your outdoor radio. Wait 30 seconds. Reconnect the injector first, then your router. Allow a few minutes for the connection to return.",
  "Slow speeds": "Try a speed test near your router or over Ethernet. Pause large downloads first. Check whether more than one device is slow.",
  "Connection keeps dropping": "Check whether all devices drop at the same time. If you can, test a device connected directly to your router by Ethernet and note when the connection drops.",
  "Other": "",
};
type Issue = keyof typeof guidance;
const topics = [
  { title: "No internet", description: "Your devices can’t get online.", Icon: WifiOff },
  { title: "Slow speeds", description: "Pages load slowly or video buffers.", Icon: Gauge },
  { title: "Connection keeps dropping", description: "Your internet works, then cuts out.", Icon: Activity },
] as const;
type TicketFields = {
  submission_key: string; phone: string; address: string; issue: Issue;
  troubleshooting: "attempted" | "skipped"; notes: string;
};

async function loadConfig(): Promise<Config> {
  const response = await fetch("/public/support/config");
  if (!response.ok) throw new Error("Online support is unavailable. Please call the office.");
  return response.json();
}

function Support() {
  const [config, setConfig] = useState<Config>();
  const [issue, setIssue] = useState<Issue>("No internet");
  const [stage, setStage] = useState<"choose" | "guide" | "form" | "resolved">("choose");
  const [attempted, setAttempted] = useState(false);
  const [pending, setPending] = useState<TicketFields>();
  const [reference, setReference] = useState("");
  const [error, setError] = useState("");
  const [captcha, setCaptcha] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const widget = useRef<string | null>(null);
  const key = useRef("");
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (stage !== "choose" || reference) heading.current?.focus();
  }, [stage, reference]);

  useEffect(() => { loadConfig().then(setConfig).catch(e => setError(e.message)); }, []);
  useEffect(() => {
    if (!config?.site_key || stage !== "form" || reference) return;
    const mount = () => {
      if (!box.current || !window.turnstile || widget.current !== null) return;
      widget.current = window.turnstile.render(box.current, {
        sitekey: config.site_key, action: "service_signup", callback: setCaptcha,
        "expired-callback": () => setCaptcha(""),
        "error-callback": () => {
          setCaptcha("");
          setError("Security verification is unavailable. Reload the page or call the office.");
        },
      });
    };
    window.signupCaptchaReady = mount;
    const script = document.createElement("script");
    if (window.turnstile) mount();
    else {
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?onload=signupCaptchaReady&render=explicit";
      script.async = true;
      script.onerror = () => setError("Security verification could not load. Call the office for help.");
      document.head.appendChild(script);
    }
    return () => {
      delete window.signupCaptchaReady;
      script.remove();
      if (widget.current !== null) window.turnstile?.remove(widget.current);
      widget.current = null;
    };
  }, [config?.site_key, stage, reference]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!config || busy || (!captcha && !config.fixture_mode)) return;
    const values = new FormData(event.currentTarget);
    key.current ||= crypto.randomUUID();
    const payload: TicketFields = pending ?? {
      submission_key: key.current, phone: String(values.get("phone")),
      address: String(values.get("address")), issue,
      troubleshooting: attempted ? "attempted" : "skipped", notes: String(values.get("notes")),
    };
    setPending(payload);
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/public/support/tickets", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Signup-CSRF": config.csrf_token },
        body: JSON.stringify({
          ...payload, turnstile_token: config.fixture_mode ? `synthetic-pass:${payload.submission_key}` : captcha,
        }),
      });
      if (!response.ok) {
        if (response.status === 429) {
          throw new Error("Too many support requests. Try again in 15 minutes or call the office.");
        }
        if (response.status === 403) setConfig(await loadConfig());
        if (response.status === 422) {
          setPending(undefined);
          throw new Error("Check the phone number and service address, then try again.");
        }
        throw new Error("We couldn’t confirm your ticket. Retry here or call the office.");
      }
      const result = await response.json();
      if (!result.reference) throw new Error("We couldn’t confirm your ticket. Retry here or call the office.");
      setReference(result.reference);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ticket submission failed. Please retry.");
    } finally {
      setBusy(false);
      setCaptcha("");
      if (widget.current !== null) window.turnstile?.reset(widget.current);
    }
  }

  return <div className="supportPage">
    <header>
      <strong><RadioTower aria-hidden="true" /> Northwest Ohio Broadband</strong>
      <span>Customer support</span>
    </header>
    <main>
      <div className="supportIntro">
        <h1>How can we help?</h1>
        <p>Troubleshoot your internet connection or open a support ticket.</p>
      </div>
      {error && <p role="alert">{error}</p>}
      <section className="supportCard" aria-label="Internet support">
        {reference ? <div role="status"><h2 ref={heading} tabIndex={-1}>Ticket received</h2><p>Your ticket number is <strong>{reference}</strong>.</p><p>Our team will use the callback number you provided.</p></div>
          : stage === "resolved" ? <div role="status"><h2 ref={heading} tabIndex={-1}>Connection restored</h2><p>If the problem returns, you can start a new support request.</p><button onClick={() => setStage("choose")}>Start again</button></div>
          : stage === "form" ? <>
            <h2 ref={heading} tabIndex={-1}>Open a trouble ticket</h2>
            {config && <form onSubmit={submit}>
              <fieldset disabled={busy || !!pending}>
                <label>Issue<select value={issue} onChange={e => {setIssue(e.target.value as Issue); setAttempted(false);}}>
                  {Object.keys(guidance).map(label => <option key={label}>{label}</option>)}
                </select></label>
                <label>10-digit callback number<input name="phone" type="tel" autoComplete="tel" minLength={7} maxLength={26} required /></label>
                <label>Service address<input name="address" autoComplete="street-address" minLength={4} maxLength={300} required /></label>
                <label>Anything else we should know?<textarea name="notes" maxLength={1000} /></label>
              </fieldset>
              <p>Enter only details about your internet issue. Keep passwords and payment details private.</p>
              <div ref={box} />
              <div className="supportActions">
                <button className="supportPrimary" disabled={busy || (!config.fixture_mode && !captcha)}>{busy ? "Submitting…" : pending ? "Retry ticket submission" : "Submit ticket"}</button>
                {!pending && <button type="button" onClick={() => setStage(attempted ? "guide" : "choose")}>Back</button>}
              </div>
            </form>}
          </> : stage === "guide" ? <>
            <h2 ref={heading} tabIndex={-1}>{issue}</h2>
            <p>{guidance[issue]}</p>
            <div className="supportActions">
              <button className="supportPrimary" onClick={() => {setAttempted(true); setStage("form");}}>Still having trouble</button>
              <button onClick={() => setStage("resolved")}>That fixed it</button>
              <button onClick={() => setStage("choose")}>Back</button>
            </div>
          </> : <>
            <h2>What’s happening with your internet?</h2>
            <div className="supportTopics">
              {topics.map(({title, description, Icon}) => <button key={title} onClick={() => {setIssue(title); setAttempted(false); setStage("guide");}}>
                <Icon aria-hidden="true" />
                <strong>{title}</strong>
                <span>{description}</span>
              </button>)}
            </div>
            <div className="supportDirect">
              <div><CircleHelp aria-hidden="true" /><span>Already tried troubleshooting?</span></div>
              <button className="supportPrimary" onClick={() => {setIssue("Other"); setAttempted(false); setStage("form");}}><Ticket aria-hidden="true" /> Open a ticket</button>
            </div>
          </>}
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<Support />);
