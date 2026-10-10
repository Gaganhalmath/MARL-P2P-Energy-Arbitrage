import { useState } from "react";
import { BarChart3, Blocks, BrainCircuit, LayoutDashboard, Menu, Network, X } from "lucide-react";
import { NavLink } from "react-router-dom";
import { useLiveData } from "../../hooks/useLiveData";

const links = [
	["/dashboard", "Command center", LayoutDashboard],
	["/marketplace", "Marketplace", BarChart3],
	["/ai-predictions", "AI forecasts", BrainCircuit],
	["/blockchain", "Settlement", Blocks],
	["/smart-grid", "Grid topology", Network],
];

export default function Sidebar() {
	const [menuOpen, setMenuOpen] = useState(false);
	const { data } = useLiveData();
	const agentCount = Object.keys(data?.agents || {}).length;

	return (
		<aside className={`sidebar${menuOpen ? " is-open" : ""}`}>
			<div className="sidebar-mobile-head">
				<NavLink className="brand" to="/dashboard" onClick={() => setMenuOpen(false)}>
					SOLAR<span>X</span><small>ENERGY EXCHANGE</small>
				</NavLink>
				<button
					className="sidebar-menu-button"
					type="button"
					aria-label={menuOpen ? "Close navigation" : "Open navigation"}
					aria-expanded={menuOpen}
					aria-controls="primary-navigation"
					onClick={() => setMenuOpen((open) => !open)}
				>
					{menuOpen ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
					<span>{menuOpen ? "Close" : "Menu"}</span>
				</button>
			</div>
			<nav id="primary-navigation" aria-label="Primary navigation">
				{links.map(([to, label, Icon]) => (
					<NavLink key={to} to={to} onClick={() => setMenuOpen(false)}>
						<Icon size={18} aria-hidden="true" />{label}
					</NavLink>
				))}
			</nav>
			<div className="sidebar-foot"><i /> {agentCount} agents received</div>
		</aside>
	);
}
