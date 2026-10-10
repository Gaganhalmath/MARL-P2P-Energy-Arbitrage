import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { MotionConfig } from "framer-motion";
import App from "./App";
import "./styles/index.css";
import "./styles/responsive.css";

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
ReactDOM.createRoot(document.getElementById("root")).render(<React.StrictMode><MotionConfig reducedMotion="user"><QueryClientProvider client={client}><BrowserRouter><App /></BrowserRouter></QueryClientProvider></MotionConfig></React.StrictMode>);
