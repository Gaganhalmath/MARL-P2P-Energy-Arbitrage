import { LogOut } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { clearDemoSession } from "../../auth/demoSession";
import { useStore } from "../../store/useStore";

export default function TopBar() {
	const status = useStore((s) => s.connectionStatus);
	const navigate = useNavigate();

	function logout() {
		clearDemoSession();
		navigate("/login", { replace: true });
	}

	return (
		<header className="topbar">
			<span>LIVE MARKET / KLS VDIT CAMPUS</span>
			<div className="topbar-actions">
				<div className="live-pill"><i /> {status}</div>
				<button aria-label="Log out" className="topbar-logout" onClick={logout} title="Log out" type="button">
					<LogOut aria-hidden="true" size={16} />
				</button>
			</div>
		</header>
	);
}
