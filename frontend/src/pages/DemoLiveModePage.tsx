import { motion } from "framer-motion";
import { CheckCircle2, Cpu, GitBranch, LockKeyhole, Network, RotateCcw, ServerCog, ShieldCheck, SlidersHorizontal, Sparkles } from "lucide-react";
import MissionPageNav from "../components/MissionPageNav";
import type { HealthResponse } from "../types/api";

type DemoLiveModePageProps = {
  health?: HealthResponse;
};

const runtimeNodes = [
  {
    id: "01",
    className: "runtime-node-request",
    icon: Network,
    title: "User Request",
    body: "Receives the uploaded document and selected analysis mode from the product interface."
  },
  {
    id: "02",
    className: "runtime-node-controller",
    icon: SlidersHorizontal,
    title: "Runtime Controller",
    body: "Decides whether the workflow should execute through deterministic demo logic or live provider-backed reasoning."
  },
  {
    id: "03",
    className: "runtime-node-demo",
    icon: Sparkles,
    title: "Demo Engine",
    body: "Runs stable portfolio-safe responses without requiring external API calls or exposing secrets."
  },
  {
    id: "04",
    className: "runtime-node-live",
    icon: Cpu,
    title: "Live Provider Engine",
    body: "Routes requests through configured backend-only LLM provider access when live mode is available."
  },
  {
    id: "05",
    className: "runtime-node-fallback",
    icon: RotateCcw,
    title: "Fallback Guard",
    body: "Keeps the product usable if live execution is unavailable, misconfigured, or intentionally disabled."
  },
  {
    id: "06",
    className: "runtime-node-report",
    icon: GitBranch,
    title: "Report Pipeline",
    body: "Returns the output into the same routed agent, evaluator, and report synthesis experience."
  }
];

const decisions = [
  {
    icon: SlidersHorizontal,
    title: "Controlled Execution",
    body: "FinFlow separates product interaction from model execution, allowing the same interface to run safely in demo mode or with live provider-backed reasoning."
  },
  {
    icon: LockKeyhole,
    title: "Server-Side Provider Access",
    body: "Live model calls are handled through the backend so API keys are never exposed to the frontend or browser runtime."
  },
  {
    icon: ShieldCheck,
    title: "Fallback Reliability",
    body: "If a provider key is missing or a live request fails, the system can fall back to deterministic demo behavior instead of breaking the user experience."
  },
  {
    icon: ServerCog,
    title: "Provider-Agnostic Foundation",
    body: "The runtime layer is designed so additional model providers can be added without rewriting the product interface or agent workflow."
  }
];

const providers = ["groq", "openai", "gemini", "anthropic", "openrouter", "ollama"];

export default function DemoLiveModePage({ health }: DemoLiveModePageProps) {
  const liveAvailable = Boolean(health?.live_available);
  const configuredProvider = providerLabel(health?.llm_provider);
  const activeProvider = health?.llm_provider && health.llm_provider !== "none" ? health.llm_provider.toLowerCase() : "";

  return (
    <div className="runtime-control-page text-white">
      <div className="runtime-control-bg" aria-hidden="true" />
      <div className="runtime-control-overlay" aria-hidden="true" />
      <div className="runtime-control-grid" aria-hidden="true" />

      <main className="runtime-control-content">
        <MissionPageNav className="runtime-control-nav" />

        <motion.header
          className="runtime-control-hero"
          initial={{ opacity: 0, y: 24, filter: "blur(14px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ duration: 0.68, ease: "easeOut" }}
        >
          <p className="eyebrow">Runtime Control Panel</p>
          <h1>Runtime Control Layer</h1>
          <p>
            A controlled execution layer that separates safe demonstration mode from provider-backed AI reasoning while keeping model access, fallback behavior, and credentials on the backend.
          </p>
        </motion.header>

        <section className="runtime-control-intro">
          <motion.div
            className="runtime-explanation-panel"
            initial={{ opacity: 0, y: 18 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.55, ease: "easeOut" }}
          >
            <p>
              FinFlow is built with a runtime control layer so the product can operate reliably in different environments. In demonstration mode, the system produces stable outputs without requiring external model access, which makes it safe for portfolio reviews, recruiter walkthroughs, and offline testing.
            </p>
            <p>
              In live mode, the backend can route requests to a configured LLM provider while keeping credentials server-side and away from the browser. If live execution is unavailable, misconfigured, or intentionally disabled, FinFlow can still remain usable through demo execution.
            </p>
            <p>
              The same runtime layer creates a foundation for future provider expansion, including Groq, OpenAI, Gemini, Anthropic, OpenRouter, and local models.
            </p>
          </motion.div>

          <RuntimeStatusConsole liveAvailable={liveAvailable} provider={configuredProvider} />
        </section>

        <section className="runtime-console-section">
          <div className="runtime-section-head">
            <p className="eyebrow">Execution Switchboard</p>
            <h2>Runtime Control Console</h2>
          </div>

          <motion.div
            className="runtime-flow-console"
            initial={{ opacity: 0, y: 22 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-120px" }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          >
            <svg className="runtime-flow-lines" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <path d="M50 12 L50 34" />
              <path d="M50 47 C38 56 28 60 22 72" />
              <path d="M50 47 C62 56 72 60 78 72" />
              <path d="M22 80 C34 88 42 90 50 92" />
              <path d="M78 80 C66 88 58 90 50 92" />
              <path d="M50 47 C50 64 50 72 50 84" />
            </svg>

            {runtimeNodes.map((node, index) => (
              <RuntimeNode key={node.id} node={node} index={index} />
            ))}
          </motion.div>
        </section>

        <section className="runtime-decisions-section">
          <div className="runtime-section-head">
            <p className="eyebrow">Engineering Layer</p>
            <h2>Runtime engineering decisions</h2>
          </div>
          <div className="runtime-decision-grid">
            {decisions.map((decision, index) => {
              const Icon = decision.icon;
              return (
                <motion.article
                  className="runtime-decision-block"
                  key={decision.title}
                  initial={{ opacity: 0, y: 16 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: "-100px" }}
                  transition={{ delay: index * 0.05, duration: 0.45, ease: "easeOut" }}
                >
                  <Icon className="h-5 w-5" />
                  <div>
                    <h3>{decision.title}</h3>
                    <p>{decision.body}</p>
                  </div>
                </motion.article>
              );
            })}
          </div>
        </section>

        <section className="runtime-provider-strip">
          <div>
            <p className="eyebrow">Provider expansion path</p>
            <span>Backend-controlled model access without exposing keys.</span>
          </div>
          <div className="runtime-provider-chips">
            {providers.map((provider) => (
              <span className={activeProvider === provider ? "active" : ""} key={provider}>
                <i />
                {providerLabel(provider)}
              </span>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}

function RuntimeNode({ node, index }: { node: (typeof runtimeNodes)[number]; index: number }) {
  const Icon = node.icon;
  return (
    <motion.article
      className={`runtime-flow-node ${node.className}`}
      initial={{ opacity: 0, y: 16, scale: 0.97 }}
      whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true }}
      transition={{ delay: index * 0.06, duration: 0.42, ease: "easeOut" }}
    >
      <div className="runtime-node-topline">
        <span>{node.id}</span>
        <Icon className="h-4 w-4" />
      </div>
      <h3>{node.title}</h3>
      <p>{node.body}</p>
    </motion.article>
  );
}

function RuntimeStatusConsole({ liveAvailable, provider }: { liveAvailable: boolean; provider: string }) {
  const rows = [
    { label: "Default Runtime", value: "Demo", tone: "green" },
    { label: "Provider", value: provider, tone: provider === "Not configured" ? "amber" : "cyan" },
    { label: "Live Available", value: liveAvailable ? "Yes" : "No", tone: liveAvailable ? "green" : "amber" },
    { label: "Credentials", value: "Backend Only", tone: "cyan" },
    { label: "Fallback", value: "Enabled", tone: "green" }
  ];

  return (
    <motion.aside
      className="runtime-status-console"
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-100px" }}
      transition={{ duration: 0.55, ease: "easeOut", delay: 0.08 }}
    >
      <div className="runtime-terminal-head">
        <span />
        <b>Runtime Status</b>
      </div>
      {rows.map((row) => (
        <div className="runtime-terminal-row" key={row.label}>
          <span>{row.label}</span>
          <b className={row.tone}>{row.value}</b>
        </div>
      ))}
    </motion.aside>
  );
}

function providerLabel(provider?: string | null) {
  const labels: Record<string, string> = {
    groq: "Groq",
    openai: "OpenAI",
    anthropic: "Anthropic",
    gemini: "Gemini",
    openrouter: "OpenRouter",
    ollama: "Ollama"
  };
  if (!provider || provider === "none") return "Not configured";
  return labels[provider.toLowerCase()] || provider;
}
