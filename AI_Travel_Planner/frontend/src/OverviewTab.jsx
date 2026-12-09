import {
  ArrowUpRight,
  BadgeIndianRupee,
  CalendarDays,
  Check,
  ChevronDown,
  Compass,
  MapPin,
  Users,
  Wallet,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDate, money } from "./formatting.js";

const CHART_COLORS = ["#5377e8", "#eda957", "#56a58b", "#9d83df", "#e98776"];

function StatCard({ icon: Icon, label, value, note, color }) {
  return <div className="stat-card"><div className={`stat-icon ${color}`}><Icon size={18} /></div><div className="stat-label">{label}</div><strong>{value}</strong><span>{note}</span></div>;
}

function BudgetDetails({ budget }) {
  return (
    <details className="budget-details" id="budget-details">
      <summary>Budget assumptions & ways to save <ChevronDown size={16} /></summary>
      <div className="details-grid">
        <div><h4>How we estimated</h4>{budget.cost_assumptions.map((item) => <p className="detail-line" key={item}><span className="bullet" />{item}</p>)}</div>
        <div><h4>Keep costs in check</h4>{budget.money_saving_alternatives.map((item) => <p className="detail-line" key={item}><span className="bullet green-bullet" />{item}</p>)}</div>
      </div>
      <p className="estimate-disclaimer">{budget.is_estimate_disclaimer}</p>
    </details>
  );
}

export default function OverviewTab({ plan }) {
  const { budget, request, destination } = plan;
  const chartData = [
    { name: "Transport", amount: budget.breakdown.transportation_inr },
    { name: "Stay", amount: budget.breakdown.accommodation_inr },
    { name: "Food", amount: budget.breakdown.food_inr },
    { name: "Activities", amount: budget.breakdown.activities_inr },
    { name: "Other", amount: budget.breakdown.other_inr },
  ];
  return (
    <div className="overview-content">
      <div className="stats-grid">
        <StatCard icon={Wallet} color="blue" label="TRIP ESTIMATE" value={money(budget.total_estimated_cost_inr)} note="Across all travelers" />
        <StatCard icon={BadgeIndianRupee} color="green" label="YOUR BUDGET" value={money(request.budget_inr)} note={budget.within_budget ? `${money(budget.remaining_budget_inr)} left to explore` : "A little over your target"} />
        <StatCard icon={Users} color="purple" label="TRAVELERS" value={request.travelers} note={request.travel_type + " trip"} />
        <StatCard icon={CalendarDays} color="amber" label="TRIP LENGTH" value={`${request.duration_days} days`} note={`${formatDate(request.start_date, { month: "short", day: "numeric" })} – ${formatDate(request.end_date, { month: "short", day: "numeric" })}`} />
      </div>
      <div className="overview-grid">
        <section className="content-card expense-card">
          <div className="card-title-row"><div><span className="section-kicker">A CLEARER PICTURE</span><h3>Where your budget goes</h3></div><span className="chart-unit">INR · ESTIMATED</span></div>
          <div className="expense-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 10, right: 8, left: 3, bottom: 0 }}>
                <CartesianGrid stroke="#eff1ed" vertical={false} />
                <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: "#858b8a", fontSize: 11 }} dy={10} />
                <YAxis axisLine={false} tickLine={false} tick={{ fill: "#929796", fontSize: 11 }} tickFormatter={(value) => value >= 1000 ? `${Math.round(value / 1000)}k` : value} width={34} />
                <Tooltip formatter={(value) => [money(value), "Estimate"]} contentStyle={{ border: "1px solid #e8ebe6", borderRadius: 12, fontSize: 12 }} />
                <Bar dataKey="amount" radius={[6, 6, 0, 0]} maxBarSize={38}>{chartData.map((item, index) => <Cell key={item.name} fill={CHART_COLORS[index]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="chart-legend">{chartData.map((item, i) => <span key={item.name}><i style={{ background: CHART_COLORS[i] }} />{item.name}</span>)}</div>
        </section>
        <section className="content-card destination-card">
          <div className="card-title-row"><div><span className="section-kicker">A PLACE TO BEGIN</span><h3>Made for {destination.primary_destination}</h3></div><div className="destination-stamp"><Compass size={19} /></div></div>
          <p className="destination-summary">{destination.summary}</p>
          <p className="destination-fit">{destination.why_it_fits}</p>
          <div className="destination-facts"><div><span>BEST TIME</span><p>{destination.climate_and_best_time}</p></div><div><span>GETTING AROUND</span><p>{destination.distance_note}</p></div></div>
          <div className="highlight-list">{destination.attractions.slice(0, 3).map((place) => <div className="highlight" key={place.name}><MapPin size={14} /><span><b>{place.name}</b><small>{place.category} · ~{place.estimated_visit_hours} hrs</small></span></div>)}</div>
        </section>
      </div>
      <div className={`budget-callout ${budget.within_budget ? "budget-ok" : "budget-over"}`}>
        <div className="callout-symbol">{budget.within_budget ? <Check size={17} /> : <Wallet size={17} />}</div>
        <div><b>{budget.within_budget ? "Looking good — this fits your budget." : "This estimate is above your target budget."}</b><span>{budget.revision_notes}</span></div>
        <a href="#budget-details">See budget details <ArrowUpRight size={14} /></a>
      </div>
      <BudgetDetails budget={budget} />
    </div>
  );
}
