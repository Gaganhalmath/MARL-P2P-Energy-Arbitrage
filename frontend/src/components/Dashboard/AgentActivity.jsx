import { motion, useReducedMotion } from "framer-motion";
import { Activity, Radio, ShieldCheck } from "lucide-react";
import { useLiveData } from "../../hooks/useLiveData";
import { useStore } from "../../store/useStore";
import "../../styles/activity.css";

const activityLabels = [
  { label: "Market simulation live", Icon: Activity },
  { label: "Agent data streaming", Icon: Radio },
  { label: "Policy dashboard active", Icon: ShieldCheck },
];

export default function AgentActivity() {
  const { data } = useLiveData();
  const connectionStatus = useStore((state) => state.connectionStatus);
  const shouldReduceMotion = useReducedMotion();
  const agents = Object.values(data?.agents || {});
  const roles = agents.reduce((counts, agent) => {
    const role = agent.type?.toLowerCase();
    if (role in counts) counts[role] += 1;
    return counts;
  }, { college: 0, solar: 0, consumer: 0 });
  const updatedAt = data?.timestamp ? new Date(data.timestamp) : null;
  const updateLabel = updatedAt && !Number.isNaN(updatedAt.getTime())
    ? updatedAt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : "--";
  const isConnected = connectionStatus === "live";

  return (
    <motion.section
      className="card activity-panel"
      initial={shouldReduceMotion ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={shouldReduceMotion ? { duration: 0 } : { duration: 0.3 }}
      aria-labelledby="ai-market-engine-title"
    >
      <div className="activity-panel-head">
        <div>
          <p className="activity-eyebrow">LIVE MARKET OPERATIONS</p>
          <h3 id="ai-market-engine-title">AI Market Engine</h3>
        </div>
        <div className="activity-connection">
          <span className={`activity-dot${isConnected ? " is-live" : ""}`} aria-hidden="true" />
          <span>Connection: {connectionStatus || "unknown"}</span>
        </div>
      </div>

      <div className="activity-layout">
        <div className="activity-signals" aria-label="Market activity">
          {activityLabels.map(({ label, Icon }, index) => (
            <motion.div
              className="activity-signal"
              key={label}
              initial={shouldReduceMotion ? false : { opacity: 0, x: -5 }}
              animate={{ opacity: 1, x: 0 }}
              transition={shouldReduceMotion ? { duration: 0 } : { duration: 0.24, delay: 0.08 + index * 0.07 }}
            >
              <span className={`activity-dot${(index === 0 ? agents.length > 0 : index === 1 ? isConnected : true) ? " is-live" : ""}`} aria-hidden="true" />
              <Icon size={14} aria-hidden="true" />
              <span>{label}</span>
            </motion.div>
          ))}
        </div>

        <div className="activity-stats">
          <div className="activity-stat activity-count">
            <span>Agents received</span>
            <strong>{agents.length}</strong>
          </div>
          <div className="activity-stat activity-roles" aria-label="Agent roles">
            <span>College</span><strong>{roles.college}</strong>
            <span>Solar</span><strong>{roles.solar}</strong>
            <span>Consumer</span><strong>{roles.consumer}</strong>
          </div>
          <div className="activity-stat">
            <span>Clearing price</span>
            <strong>{Number.isFinite(data?.clearing_price) ? `${data.clearing_price.toFixed(2)} Rs/kWh` : "--"}</strong>
          </div>
          <div className="activity-stat">
            <span>Latest update</span>
            <strong>{updateLabel}</strong>
          </div>
        </div>
      </div>
    </motion.section>
  );
}