import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { AlertCircle, CheckCircle2, LoaderCircle } from "lucide-react";
import { api, readError } from "../../api/client";
import "../../styles/activity.css";

const stages = ["Awaiting settlement", "Submitting", "Confirmed"];

export default function SettleButton() {
	const client = useQueryClient();
	const shouldReduceMotion = useReducedMotion();
	const mutation = useMutation({
		mutationFn: () => api.post("/api/blockchain/settle"),
		onSuccess: () => client.invalidateQueries({ queryKey: ["transactions"] }),
	});
	const result = mutation.data?.data;
	const transactions = result?.transactions || [];
	const settledCount = result?.settled ?? transactions.length;
	const confirmed = mutation.isSuccess && settledCount > 0;
	const activeStage = mutation.isPending ? 1 : confirmed ? 2 : 0;
	const statusKey = mutation.isPending ? "processing" : mutation.isError ? "error" : mutation.isSuccess ? "success" : "idle";
	const shortenHash = (hash) => {
		if (typeof hash !== "string" || !hash) return "Hash unavailable";
		return hash.length > 14 ? `${hash.slice(0, 8)}…${hash.slice(-6)}` : hash;
	};

	return (
		<div className="settlement-action">
			<button disabled={mutation.isPending} onClick={() => mutation.mutate()}>
				{mutation.isPending ? "Submitting settlement…" : "Settle completed trades"}
			</button>

			<ol className="settlement-stages" aria-label="Settlement progress">
				{stages.map((stage, index) => (
					<li
						className={index < activeStage ? "is-complete" : index === activeStage ? "is-current" : ""}
						aria-current={index === activeStage ? "step" : undefined}
						key={stage}
					>
						<span aria-hidden="true" />
						{stage}
					</li>
				))}
			</ol>

			<AnimatePresence mode="wait" initial={false}>
				{mutation.isPending && (
					<motion.div
						className="settlement-feedback is-processing"
						key={statusKey}
						role="status"
						aria-live="polite"
						initial={shouldReduceMotion ? false : { opacity: 0, y: 5 }}
						animate={{ opacity: 1, y: 0 }}
						exit={shouldReduceMotion ? { opacity: 1, y: 0, transition: { duration: 0 } } : { opacity: 0, y: -4 }}
						transition={shouldReduceMotion ? { duration: 0 } : undefined}
					>
						<LoaderCircle className="settlement-feedback-icon is-spinning" size={18} aria-hidden="true" />
						<div>
							<strong>Submitting settlement batch</strong>
							<p>Validating escrow → recording trades → waiting for confirmation</p>
						</div>
					</motion.div>
				)}

				{mutation.isSuccess && (
					<motion.div
						className="settlement-feedback is-confirmed"
						key={statusKey}
						role="status"
						aria-live="polite"
						initial={shouldReduceMotion ? false : { opacity: 0, y: 5 }}
						animate={{ opacity: 1, y: 0 }}
						exit={shouldReduceMotion ? { opacity: 1, y: 0, transition: { duration: 0 } } : { opacity: 0, y: -4 }}
						transition={shouldReduceMotion ? { duration: 0 } : undefined}
					>
						<CheckCircle2 className="settlement-feedback-icon" size={18} aria-hidden="true" />
						<div>
							<strong>{settledCount ? "Settlement confirmed" : "Settlement check complete"}</strong>
							<p>{settledCount ? `${settledCount} transaction${settledCount === 1 ? "" : "s"} settled` : "No unsettled trades found."}</p>
							{!!transactions.length && (
								<ul className="settlement-hashes" aria-label="Settled transaction hashes">
									{transactions.map((transaction) => (
										<li key={transaction.trade_id ?? transaction.tx_hash}>
											<span>{shortenHash(transaction.tx_hash)}</span>
										</li>
									))}
								</ul>
							)}
						</div>
					</motion.div>
				)}

				{mutation.isError && (
					<motion.div
						className="settlement-feedback is-error"
						key={statusKey}
						role="alert"
						initial={shouldReduceMotion ? false : { opacity: 0, y: 5 }}
						animate={{ opacity: 1, y: 0 }}
						exit={shouldReduceMotion ? { opacity: 1, y: 0, transition: { duration: 0 } } : { opacity: 0, y: -4 }}
						transition={shouldReduceMotion ? { duration: 0 } : undefined}
					>
						<AlertCircle className="settlement-feedback-icon" size={18} aria-hidden="true" />
						<div>
							<strong>Settlement failed</strong>
							<p>{readError(mutation.error)}</p>
						</div>
					</motion.div>
				)}
			</AnimatePresence>
		</div>
	);
}
