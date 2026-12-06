import React from "react";
import { createRoot } from "react-dom/client";
import "../app/globals.css";
import Page from "../app/page";
import {initializeAppearance} from "../lib/appearance";
import "../components/product/Theme.css";

initializeAppearance();

createRoot(document.getElementById("root")!).render(<React.StrictMode><Page /></React.StrictMode>);
