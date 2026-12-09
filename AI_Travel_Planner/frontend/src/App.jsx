import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  Backpack,
  BadgeIndianRupee,
  CalendarDays,
  Check,
  ChevronDown,
  CircleHelp,
  Clock3,
  Compass,
  Hotel,
  LoaderCircle,
  LogOut,
  Map,
  MapPin,
  Menu,
  Plane,
  Plus,
  Sparkles,
  TrainFront,
  Trash2,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { formatDate, money } from "./formatting.js";

const OverviewTab = lazy(() => import("./OverviewTab.jsx"));
const MapTab = lazy(() => import("./MapTab.jsx"));

const API_BASE = import.meta.env.VITE_API_URL || "";
let csrfToken = "";
const DESTINATIONS = ["Jaipur", "Goa", "Manali", "Delhi", "Kerala", "Other"];
const INTERESTS = [
  "Culture & history",
  "Food",
  "Nature",
  "Adventure",
  "Beaches",
  "Relaxation",
  "Family activities",
  "Architecture",
  "Shopping",
];
function getDefaultDates() {
  const start = new Date();
  start.setDate(start.getDate() + 14);
  const end = new Date(start);
  end.setDate(end.getDate() + 2);
  const toISO = (date) => {
    const adjusted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return adjusted.toISOString().slice(0, 10);
  };
  return { start: toISO(start), end: toISO(end) };
}

async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...options.headers,
  };
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    method,
    credentials: "include",
    headers,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = Array.isArray(payload.detail) ? payload.detail[0]?.msg : payload.detail;
    const error = new Error(detail || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return response;
}

function Sidebar({ page, setPage, health, onNewPlan, open, onClose }) {
  return (
    <>
      {open && <button className="sidebar-backdrop" onClick={onClose} aria-label="Close navigation" />}
      <aside className={`sidebar ${open ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Compass size={21} strokeWidth={2.2} /></div>
          <span>voyage<span className="brand-ai">ai</span></span>
          <button className="icon-button sidebar-close" onClick={onClose} aria-label="Close menu"><X size={18} /></button>
        </div>
        <button className="new-plan-button" onClick={() => { onNewPlan(); onClose(); }}>
          <Plus size={17} /> New travel plan
        </button>
        <div className="nav-caption">WORKSPACE</div>
        <nav className="primary-nav">
          <button className={page === "planner" ? "nav-item active" : "nav-item"} onClick={() => { setPage("planner"); onClose(); }}>
            <Compass size={18} /> Trip planner
          </button>
          <button className={page === "history" ? "nav-item active" : "nav-item"} onClick={() => { setPage("history"); onClose(); }}>
            <Clock3 size={18} /> Your journeys
          </button>
        </nav>
        <div className="sidebar-bottom">
          <div className="privacy-card">
            <div className="privacy-icon"><BadgeIndianRupee size={16} /></div>
            <div><b>Your plan, your pace</b><span>Saved encrypted, with your consent.</span></div>
          </div>
          <div className="connection-status">
            <span className={`status-dot ${health?.status === "ok" ? "online" : ""}`} />
            {health?.llm_configured ? `AI connected · ${health.llm_provider}` : "Demo mode · ready to plan"}
          </div>
          <div className="sidebar-footer">Thoughtful travel starts here <span>✳</span></div>
        </div>
      </aside>
    </>
  );
}

function Header({ page, setMenuOpen, user, onLogout }) {
  return (
    <header className="topbar">
      <button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
      <div className="breadcrumb"><span>Workspace</span><span className="crumb-slash">/</span><b>{page === "history" ? "Your journeys" : "Trip planner"}</b></div>
      <div className="topbar-right">
        <span className="secure-label"><span className="secure-dot" /> Your details stay private</span>
        <span className="account-email">{user.email}</span>
        <button className="sign-out-button" onClick={onLogout}><LogOut size={14} /> Sign out</button>
      </div>
    </header>
  );
}

function PlannerForm({ onGenerate, loading, health }) {
  const dates = useMemo(getDefaultDates, []);
  const [values, setValues] = useState({
    starting_location: "Mumbai",
    destination_preference: "Jaipur",
    custom_destination: "",
    budget_inr: 50000,
    start_date: dates.start,
    end_date: dates.end,
    travelers: 2,
    travel_type: "Friends",
    preferred_transport: "Any",
    accommodation_preference: "Standard",
    travel_preferences: ["Culture & history", "Food"],
  });
  const [formError, setFormError] = useState("");
  const [consentToStorage, setConsentToStorage] = useState(false);

  const set = (key, value) => setValues((current) => ({ ...current, [key]: value }));
  const toggleInterest = (interest) => {
    setValues((current) => ({
      ...current,
      travel_preferences: current.travel_preferences.includes(interest)
        ? current.travel_preferences.filter((item) => item !== interest)
        : [...current.travel_preferences, interest],
    }));
  };
  const submit = async (event) => {
    event.preventDefault();
    setFormError("");
    const destination =
      values.custom_destination.trim() ||
      (values.destination_preference === "Other" ? "" : values.destination_preference);
    if (!destination) {
      setFormError("Add a destination to continue.");
      return;
    }
    if (!values.starting_location.trim()) {
      setFormError("Add your starting location.");
      return;
    }
    if (values.end_date < values.start_date) {
      setFormError("Your return date must be on or after your departure date.");
      return;
    }
    const durationDays =
      Math.round(
        (new Date(`${values.end_date}T12:00:00`) - new Date(`${values.start_date}T12:00:00`)) /
          86400000,
      ) + 1;
    try {
      await onGenerate({
        starting_location: values.starting_location.trim(),
        destination_preference: destination,
        budget_inr: Number(values.budget_inr),
        duration_days: durationDays,
        travelers: Number(values.travelers),
        start_date: values.start_date,
        end_date: values.end_date,
        travel_type: values.travel_type,
        preferred_transport: values.preferred_transport,
        accommodation_preference: values.accommodation_preference,
        travel_preferences: values.travel_preferences,
        consent_to_storage: consentToStorage,
      });
    } catch (error) {
      setFormError(error.message);
    }
  };

  return (
    <section className="planner-layout">
      <form className="planner-card" onSubmit={submit}>
        <div className="section-heading">
          <div>
            <div className="section-kicker">YOUR NEXT CHAPTER</div>
            <h2>Where will you wander?</h2>
            <p>A few details help us make this journey yours.</p>
          </div>
          <div className="form-decoration"><Plane size={22} /></div>
        </div>

        <div className="form-grid">
          <label className="field">
            <span>Destination</span>
            <div className="input-wrap"><MapPin size={16} /><select value={values.destination_preference} onChange={(e) => set("destination_preference", e.target.value)}>{DESTINATIONS.map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={15} className="select-chevron" /></div>
          </label>
          <label className="field">
            <span>Starting from</span>
            <div className="input-wrap"><MapPin size={16} /><input value={values.starting_location} onChange={(e) => set("starting_location", e.target.value)} placeholder="City or airport" /></div>
          </label>
          <label className="field full-field">
            <span>Another destination? <small>Optional</small></span>
            <div className="input-wrap"><Compass size={16} /><input value={values.custom_destination} onChange={(e) => set("custom_destination", e.target.value)} placeholder="Enter a destination to personalize your trip" /></div>
          </label>
          <label className="field">
            <span>Departure</span>
            <div className="input-wrap"><CalendarDays size={16} /><input type="date" value={values.start_date} onChange={(e) => set("start_date", e.target.value)} required /></div>
          </label>
          <label className="field">
            <span>Return</span>
            <div className="input-wrap"><CalendarDays size={16} /><input type="date" min={values.start_date} value={values.end_date} onChange={(e) => set("end_date", e.target.value)} required /></div>
          </label>
          <label className="field">
            <span>Total budget <small>INR</small></span>
            <div className="input-wrap"><Wallet size={16} /><span className="currency-prefix">₹</span><input type="number" min="1000" max="50000000" step="1000" value={values.budget_inr} onChange={(e) => set("budget_inr", e.target.value)} required /></div>
          </label>
          <label className="field">
            <span>Travelers</span>
            <div className="input-wrap"><Users size={16} /><input type="number" min="1" max="30" value={values.travelers} onChange={(e) => set("travelers", e.target.value)} required /></div>
          </label>
          <label className="field">
            <span>Travel style</span>
            <div className="input-wrap"><Sparkles size={16} /><select value={values.travel_type} onChange={(e) => set("travel_type", e.target.value)}>{["Adventure", "Family", "Friends", "Romantic", "Religious", "Solo"].map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={15} className="select-chevron" /></div>
          </label>
          <label className="field">
            <span>Getting there</span>
            <div className="input-wrap"><TrainFront size={16} /><select value={values.preferred_transport} onChange={(e) => set("preferred_transport", e.target.value)}>{["Any", "Train", "Bus", "Flight", "Car"].map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={15} className="select-chevron" /></div>
          </label>
          <label className="field">
            <span>Stay preference</span>
            <div className="input-wrap"><Hotel size={16} /><select value={values.accommodation_preference} onChange={(e) => set("accommodation_preference", e.target.value)}>{["Budget", "Standard", "Luxury"].map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={15} className="select-chevron" /></div>
          </label>
          <fieldset className="field full-field interests-field">
            <legend>What are you drawn to?</legend>
            <div className="interest-list">
              {INTERESTS.map((interest) => (
                <button key={interest} type="button" className={`interest-chip ${values.travel_preferences.includes(interest) ? "selected" : ""}`} onClick={() => toggleInterest(interest)}>
                  {values.travel_preferences.includes(interest) && <Check size={13} />}{interest}
                </button>
              ))}
            </div>
          </fieldset>
        </div>
        <label className="storage-consent">
          <input
            type="checkbox"
            checked={consentToStorage}
            onChange={(event) => setConsentToStorage(event.target.checked)}
          />
          <span>
            Save this plan in my encrypted travel history. Optional; leave unchecked to create
            a plan without storing it.
          </span>
        </label>
        {formError && <div className="form-error" role="alert">{formError}</div>}
        <div className="form-footer">
          <span><CircleHelp size={15} /> Estimates are for planning, not booking quotes.</span>
          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? <><LoaderCircle size={17} className="spin" /> Creating your plan</> : <><Sparkles size={16} /> Create my travel plan <ArrowRight size={16} /></>}
          </button>
        </div>
        {!health?.llm_configured && <div className="demo-footnote"><span className="demo-dot" /> Demo mode works without API keys. Add a Groq key to enable AI-generated recommendations.</div>}
      </form>

      <aside className="planner-aside">
        <div className="aside-photo">
          <div className="photo-shade" />
          <div className="photo-label"><span className="photo-pin"><MapPin size={14} /></span> A little inspiration</div>
          <div className="photo-copy"><span>THE WORLD,</span><br /><b>at your pace.</b></div>
          <div className="photo-bottom">Make room for the unexpected.</div>
        </div>
        <div className="agent-preview">
          <div className="preview-heading"><div><span className="section-kicker">THE PLANNING STUDIO</span><h3>Good trips take teamwork.</h3></div><div className="sparkle-badge"><Sparkles size={17} /></div></div>
          <AgentMini icon={<Compass size={16} />} name="Destination" detail="Places that feel like you" color="blue" />
          <AgentMini icon={<Wallet size={16} />} name="Budget" detail="A clear-eyed cost estimate" color="amber" />
          <AgentMini icon={<Hotel size={16} />} name="Stay finder" detail="Listings and estimates, clearly labeled" color="purple" />
          <AgentMini icon={<CalendarDays size={16} />} name="Itinerary" detail="A day with room to breathe" color="green" />
          <AgentMini icon={<Check size={16} />} name="Coordinator" detail="One plan, carefully checked" color="rose" />
        </div>
        <div className="aside-note"><span>✳</span> Your itinerary is a starting point, not a schedule to rush through.</div>
      </aside>
    </section>
  );
}

function AgentMini({ icon, name, detail, color }) {
  return <div className="agent-mini"><div className={`mini-icon ${color}`}>{icon}</div><div><b>{name}</b><span>{detail}</span></div><Check size={14} className="mini-check" /></div>;
}

function ItineraryTab({ plan }) {
  return (
    <div className="itinerary-content">
      <div className="itinerary-intro"><div><span className="section-kicker">A GENTLE RHYTHM</span><h3>Days made for discovering</h3><p>{plan.itinerary.overview}</p></div><div className="itinerary-count"><CalendarDays size={17} />{plan.itinerary.days.length} days</div></div>
      <div className="day-list">
        {plan.itinerary.days.map((day) => (
          <article className="day-card" key={day.day_number}>
            <div className="day-marker"><span>DAY</span><b>{String(day.day_number).padStart(2, "0")}</b><i /></div>
            <div className="day-main">
              <div className="day-heading"><div><h4>{day.theme}</h4><span className="day-total"><Wallet size={13} /> Day estimate {money(day.day_estimated_cost_inr)}</span></div><ChevronDown size={17} className="day-chevron" /></div>
              <div className="activity-grid">
                {["morning", "afternoon", "evening"].map((period, index) => {
                  const activity = day[period];
                  return <div className="activity-card" key={period}><div className="activity-period"><span className={`time-dot time-${period}`} />{activity.time_of_day}<span className="activity-time">{activity.time_window}</span></div><h5>{activity.title}</h5><p>{activity.description}</p><div className="activity-meta"><span><Clock3 size={13} />{activity.duration_hours} hrs</span><span><MapPin size={13} />{activity.location_name}</span></div><div className="activity-transit">{activity.transit_note}</div></div>;
                })}
              </div>
              {day.meal_suggestions?.length > 0 && <div className="meal-note"><span>MEALS</span>{day.meal_suggestions.join(" · ")}</div>}
            </div>
          </article>
        ))}
      </div>
      <div className="packing-box"><div className="packing-icon"><Backpack size={18} /></div><div><h4>Little things worth remembering</h4>{plan.itinerary.packing_and_logistics_tips.map((tip) => <p key={tip}><Check size={13} />{tip}</p>)}</div></div>
    </div>
  );
}

function HotelTab({ hotels }) {
  return (
    <div className="hotel-content">
      <div className="itinerary-intro"><div><span className="section-kicker">A PLACE TO REST</span><h3>Stay options for your style</h3><p>Choose the feel of your stay. Confirm real rates and rooms directly before booking.</p></div><div className="destination-stamp"><Hotel size={20} /></div></div>
      <div className={`hotel-source-note ${hotels.listings_verified ? "verified-note" : ""}`}>
        <span className="source-badge">{hotels.listings_verified ? <><Check size={13} /> GOOGLE PLACES LISTINGS</> : <><CircleHelp size={13} /> DEMO CATEGORIES</>}</span>
        <p>{hotels.listings_verified ? "Property details were returned by Google Places. This does not verify room availability or rates." : "These are example stay categories only, not named or verified hotels. No live listings or booking prices are available in demo mode."}</p>
        {hotels.warning && <p className="hotel-warning">{hotels.warning}</p>}
      </div>
      <div className="hotel-grid">
        {hotels.options.map((hotel, index) => (
          <article className={`hotel-card ${hotel.tier === hotels.selected_tier ? "hotel-recommended" : ""}`} key={hotel.tier}>
            <div className={`hotel-art hotel-art-${index}`}><div className="hotel-art-label">{hotel.tier} stay</div><div className="hotel-building"><span /><span /><span /><span /><span /><span /><span /><span /><span /></div></div>
            <div className="hotel-body"><div className="hotel-title-row"><h4>{hotel.name}</h4>{hotel.tier === hotels.selected_tier && <span className="recommended-pill">YOUR PICK</span>}</div><p className="hotel-address"><MapPin size={13} />{hotel.address}</p><div className="hotel-rating">{hotel.rating != null ? <><span>★</span> {hotel.rating} <small>Google rating</small></> : <span className="muted-rating">No rating available</span>}</div><div className="hotel-price"><div><strong>{money(hotel.estimated_nightly_rate_inr)}</strong><span> / room / night</span></div><small>Estimated trip total · {money(hotel.estimated_total_inr)}</small></div><div className="estimate-tag"><BadgeIndianRupee size={13} /> Planning estimate only</div>{hotel.google_maps_uri && <a className="listing-link" href={hotel.google_maps_uri} target="_blank" rel="noreferrer">View Google listing <ArrowUpRight size={14} /></a>}</div>
          </article>
        ))}
      </div>
      <div className="hotel-disclaimer"><CircleHelp size={16} /><span>{hotels.disclaimer}</span></div>
    </div>
  );
}

function AgentsTab({ plan }) {
  const icons = [Compass, Hotel, Wallet, CalendarDays, Check];
  return (
    <div className="agents-content">
      <div className="itinerary-intro"><div><span className="section-kicker">BEHIND THE PLAN</span><h3>Thoughtful minds at work</h3><p>Each specialist contributes to one shared plan, then the coordinator checks the result.</p></div><div className="sparkle-badge large"><Sparkles size={19} /></div></div>
      <div className="agent-result-list">{plan.agent_logs.map((agent, index) => { const Icon = icons[index] || Check; return <div className="agent-result" key={agent.agent}><div className={`agent-result-icon result-${index}`}><Icon size={18} /></div><div className="agent-result-body"><div className="agent-result-name">{agent.agent}<span className="complete-tag"><Check size={12} /> Complete</span></div><p>{agent.detail}</p></div><span className="agent-mode">{agent.mode}</span></div>; })}</div>
      <div className="coordinator-box"><div className="coordinator-title"><div className="mini-icon green"><Check size={16} /></div><div><h4>Coordinator's final checks</h4><p>Here's what was verified before sharing your plan.</p></div></div><div className="check-list">{Object.entries(plan.coordinator.checks).map(([name, value]) => { const passed = name === "hotel_availability_claimed" ? value === false : value; const label = name === "hotel_availability_claimed" ? "No hotel availability is claimed" : name.replaceAll("_", " "); return <div className="check-row" key={name}><span className={passed ? "check-indicator" : "check-indicator check-warning"}>{passed ? <Check size={12} /> : <X size={12} />}</span>{label}<b>{passed ? "Passed" : "Needs attention"}</b></div>; })}</div>{plan.coordinator.notes.map((note) => <p className="coordinator-note" key={note}><span>✳</span>{note}</p>)}</div>
    </div>
  );
}

function PlanView({ plan, onBack, onMap, loadingMap }) {
  const [activeTab, setActiveTab] = useState("Overview");
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfError, setPdfError] = useState("");
  const mapData = plan.map_data || { status: "not_requested", markers: [], unresolved_locations: [] };
  const downloadPdf = async () => {
    setPdfLoading(true);
    setPdfError("");
    try {
      const response = plan.id
        ? await api(`/api/plans/${plan.id}/pdf`)
        : await api("/api/plans/pdf", {
            method: "POST",
            body: JSON.stringify({ plan }),
          });
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `voyageai-${plan.destination.primary_destination.toLowerCase().replaceAll(" ", "-")}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      setPdfError(error.message);
    } finally {
      setPdfLoading(false);
    }
  };
  const tabs = ["Overview", "Itinerary", "Stay options", "Map", "The agents"];

  return (
    <div className="plan-page">
      <button className="back-link" onClick={onBack}><ArrowRight size={15} className="back-arrow" /> Back to planner</button>
      <div className="plan-hero">
        <div className="plan-hero-overlay" />
        <div className="plan-hero-content"><div className="plan-kicker"><span className="plan-live-dot" /> YOUR JOURNEY IS TAKING SHAPE</div><h1>{plan.destination.primary_destination}<span>.</span></h1><p>{plan.destination.summary}</p><div className="plan-hero-meta"><span><CalendarDays size={14} />{formatDate(plan.request.start_date, { month: "short", day: "numeric" })} – {formatDate(plan.request.end_date, { month: "short", day: "numeric", year: "numeric" })}</span><i /><span><Users size={14} />{plan.request.travelers} travelers</span><i /><span><Compass size={14} />{plan.request.travel_type}</span></div></div>
        <div className="plan-hero-aside"><span>YOUR TRIP ESTIMATE</span><b>{money(plan.budget.total_estimated_cost_inr)}</b><small>for {plan.request.duration_days} days · {plan.request.travelers} {Number(plan.request.travelers) === 1 ? "traveler" : "travelers"}</small></div>
      </div>
      <div className={`plan-budget-banner ${plan.budget.within_budget ? "" : "over-budget-banner"}`}><span className="banner-check">{plan.budget.within_budget ? <Check size={16} /> : <Wallet size={16} />}</span><span><b>{plan.budget.within_budget ? `Within budget · ${money(plan.budget.remaining_budget_inr)} left` : `Over budget by ${money(Math.abs(plan.budget.remaining_budget_inr))}`}</b><small>against your {money(plan.request.budget_inr)} target</small></span><div className="banner-progress"><i style={{ width: `${Math.min(plan.budget.utilization_percent || (plan.budget.total_estimated_cost_inr / plan.request.budget_inr) * 100, 100)}%` }} /></div><span className="banner-percent">{Math.round(plan.budget.utilization_percent || 0)}%</span></div>

      <div className="plan-toolbar"><div className="plan-tabs">{tabs.map((tab) => <button key={tab} onClick={() => setActiveTab(tab)} className={`plan-tab ${activeTab === tab ? "tab-active" : ""}`}>{tab === "Overview" ? <Compass size={15} /> : tab === "Itinerary" ? <CalendarDays size={15} /> : tab === "Stay options" ? <Hotel size={15} /> : tab === "Map" ? <Map size={15} /> : <Sparkles size={15} />}{tab}</button>)}</div><button className="secondary-button download-button" onClick={downloadPdf} disabled={pdfLoading}>{pdfLoading ? <LoaderCircle size={15} className="spin" /> : <ArrowDownToLine size={15} />}Download PDF</button></div>
      {pdfError && <div className="form-error">{pdfError}</div>}
      <div className="plan-panel">
        {activeTab === "Overview" && <Suspense fallback={<div className="loading-panel"><LoaderCircle size={20} className="spin" />Loading trip overview…</div>}><OverviewTab plan={plan} /></Suspense>}
        {activeTab === "Itinerary" && <ItineraryTab plan={plan} />}
        {activeTab === "Stay options" && <HotelTab hotels={plan.hotels} />}
        {activeTab === "Map" && <Suspense fallback={<div className="loading-panel"><LoaderCircle size={20} className="spin" />Loading interactive map…</div>}><MapTab mapData={mapData} onLoadMap={onMap} loadingMap={loadingMap} /></Suspense>}
        {activeTab === "The agents" && <AgentsTab plan={plan} />}
      </div>
      <div className="plan-endnote"><span>✳</span> Treat this as a thoughtful starting point. Verify schedules, fees and bookings before you go.</div>
    </div>
  );
}

function HistoryView({ history, loading, onOpen, onRefresh, onDeleteHistory, deleting }) {
  return (
    <div className="history-page">
      <div className="page-intro"><div><span className="section-kicker">YOUR TRAVEL JOURNAL</span><h1>Journeys to remember<span>.</span></h1><p>Your saved plans, ready whenever you are.</p></div><div className="history-actions"><button className="secondary-button" onClick={onRefresh}><Clock3 size={15} /> Refresh history</button><button className="secondary-button delete-history-button" onClick={onDeleteHistory} disabled={deleting || history.length === 0}>{deleting ? <LoaderCircle size={15} className="spin" /> : <Trash2 size={15} />} Delete saved history</button></div></div>
      {loading ? <div className="loading-panel"><LoaderCircle className="spin" size={22} />Loading your saved plans…</div> : history.length === 0 ? <div className="empty-history"><div className="empty-icon"><Compass size={26} /></div><h3>Your next journey starts here.</h3><p>Once you create a travel plan, you can find it here.</p><button className="primary-button" onClick={() => onOpen(null)}><Plus size={16} /> Start planning</button></div> :
        <div className="history-grid">{history.map((item, index) => <button className="history-card" key={item.id} onClick={() => onOpen(item.id)}><div className={`history-art history-art-${index % 4}`}><span>{item.duration_days} day{item.duration_days === 1 ? "" : "s"}</span><div><MapPin size={14} />{item.starting_location} <ArrowRight size={13} /> {item.resolved_destination}</div></div><div className="history-card-content"><div className="history-title-row"><h3>{item.resolved_destination}</h3><ArrowUpRight size={17} /></div><p><CalendarDays size={13} />{formatDate(item.created_at.slice(0, 10))} · {item.travelers} traveler{item.travelers === 1 ? "" : "s"}</p><div className="history-card-foot"><span>Estimated trip cost</span><b>{money(item.total_estimated_cost_inr)}</b></div><span className={`history-budget-tag ${item.within_budget ? "history-budget-ok" : "history-budget-over"}`}>{item.within_budget ? "Within budget" : "Over budget"}</span></div></button>)}</div>}
    </div>
  );
}

function AuthView({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setFormError("");
    setSubmitting(true);
    try {
      const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const response = await api(path, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      onAuthenticated(await response.json());
    } catch (error) {
      setFormError(error.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="brand auth-brand"><div className="brand-mark"><Compass size={21} /></div><span>voyage<span className="brand-ai">ai</span></span></div>
        <span className="section-kicker">PRIVATE TRAVEL PLANNING</span>
        <h1>{mode === "register" ? "Create your account." : "Welcome back."}</h1>
        <p>Sign in to keep your travel plans private and access your saved history.</p>
        <form onSubmit={submit}>
          <label className="field"><span>Email</span><div className="input-wrap"><input type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required maxLength={254} /></div></label>
          <label className="field"><span>Password</span><div className="input-wrap"><input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} required minLength={mode === "register" ? 12 : 1} maxLength={72} /></div></label>
          {mode === "register" && <small className="auth-hint">Use at least 12 characters. Passwords are hashed with bcrypt.</small>}
          {formError && <div className="form-error" role="alert">{formError}</div>}
          <button className="primary-button auth-submit" type="submit" disabled={submitting}>{submitting ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}{mode === "register" ? "Create account" : "Sign in"}</button>
        </form>
        <button className="auth-switch" onClick={() => { setMode(mode === "register" ? "login" : "register"); setFormError(""); }}>
          {mode === "register" ? "Already have an account? Sign in" : "New here? Create an account"}
        </button>
      </section>
    </main>
  );
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [page, setPage] = useState("planner");
  const [plan, setPlan] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [loadingMap, setLoadingMap] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [deletingHistory, setDeletingHistory] = useState(false);
  const [error, setError] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const response = await api("/api/plans");
      setHistory(await response.json());
    } catch (err) {
      setError(err.message);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    api("/api/health")
      .then((response) => response.json())
      .then(setHealth)
      .catch((err) => setError(`API unavailable: ${err.message}`));
    api("/api/auth/me")
      .then((response) => response.json())
      .then(async (auth) => {
        csrfToken = auth.csrf_token;
        setUser(auth.user);
        await refreshHistory();
      })
      .catch((err) => {
        csrfToken = "";
        if (err.status !== 401) setError(err.message);
      })
      .finally(() => setAuthChecking(false));
  }, [refreshHistory]);

  const acceptAuthentication = (auth) => {
    csrfToken = auth.csrf_token;
    setUser(auth.user);
    setError("");
    refreshHistory();
  };
  const logout = async () => {
    try {
      await api("/api/auth/logout", { method: "POST" });
      csrfToken = "";
      setUser(null);
      setPlan(null);
      setHistory([]);
      setPage("planner");
    } catch (err) {
      setError(err.message);
    }
  };
  const newPlan = () => {
    setPlan(null);
    setPage("planner");
    setError("");
  };
  const generatePlan = async (request) => {
    setLoading(true);
    setError("");
    try {
      const response = await api("/api/plans", { method: "POST", body: JSON.stringify(request) });
      const result = await response.json();
      setPlan(result);
      setPage("planner");
      if (result.id) await refreshHistory();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err.message);
      throw err;
    } finally {
      setLoading(false);
    }
  };
  const openHistoryPlan = async (id) => {
    if (id == null) {
      newPlan();
      return;
    }
    setLoading(true);
    setError("");
    try {
      const response = await api(`/api/plans/${id}`);
      setPlan(await response.json());
      setPage("planner");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };
  const loadMap = async () => {
    if (!plan) return;
    setLoadingMap(true);
    setError("");
    try {
      const saved = Boolean(plan.id);
      const response = await api(
        saved ? `/api/plans/${plan.id}/map` : "/api/maps/preview",
        {
          method: "POST",
          body: JSON.stringify(
            saved
              ? {}
              : {
                  starting_location: plan.request.starting_location,
                  destination: plan.destination.primary_destination,
                  region_or_country: plan.destination.region_or_country,
                  attractions: plan.destination.attractions.map((item) => item.name),
                },
          ),
        },
      );
      const mapData = await response.json();
      setPlan((current) => ({ ...current, map_data: mapData }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMap(false);
    }
  };
  const deleteHistory = async () => {
    if (!window.confirm("Permanently delete all saved travel plans from your account?")) return;
    setDeletingHistory(true);
    setError("");
    try {
      await api("/api/me/history", {
        method: "DELETE",
        body: JSON.stringify({ confirmation: true }),
      });
      setHistory([]);
      if (plan?.id) setPlan(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setDeletingHistory(false);
    }
  };

  if (authChecking) {
    return <main className="auth-shell"><div className="loading-panel"><LoaderCircle size={20} className="spin" />Checking your session…</div></main>;
  }
  if (!user) return <AuthView onAuthenticated={acceptAuthentication} />;

  return (
    <div className="app-shell">
      <Sidebar page={page} setPage={setPage} health={health} onNewPlan={newPlan} open={menuOpen} onClose={() => setMenuOpen(false)} />
      <main className="main-shell">
        <Header page={page} setMenuOpen={setMenuOpen} user={user} onLogout={logout} />
        {error && <div className="global-error" role="alert"><CircleHelp size={17} /><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error"><X size={16} /></button></div>}
        <div className="page-content">
          {page === "history" ? <HistoryView history={history} loading={historyLoading} onOpen={openHistoryPlan} onRefresh={refreshHistory} onDeleteHistory={deleteHistory} deleting={deletingHistory} /> :
            plan ? <PlanView plan={plan} onBack={newPlan} onMap={loadMap} loadingMap={loadingMap} /> :
              <>
                <div className="welcome-strip"><div><span className="welcome-mark">✳</span><span>GOOD JOURNEYS BEGIN WITH A GOOD PLAN</span></div><span>Take the scenic route.</span></div>
                <PlannerForm onGenerate={generatePlan} loading={loading} health={health} />
              </>}
        </div>
        <footer className="app-footer"><span>© {new Date().getFullYear()} VoyageAI</span><span>Thoughtful plans. More meaningful miles. <i>✳</i></span><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">Map data © OpenStreetMap</a></footer>
      </main>
    </div>
  );
}
