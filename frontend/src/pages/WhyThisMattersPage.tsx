import { motion } from "framer-motion";
import { CheckCircle2, Layers3, Lightbulb, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { useEffect, useRef, useState } from "react";
import MissionPageNav from "../components/MissionPageNav";

const WHY_VIDEO_SRC = "/videos/why-this-matters-spotlight-bg.mp4";
const SPOTLIGHT_R = 270;

const proofPoints = [
  {
    number: "01",
    title: "Product thinking",
    body: "FinFlow turns a messy finance problem into a usable product flow: upload, interpret, review, and act. It shows the ability to think beyond code and shape a workflow a real user can understand, navigate, and trust during analysis.",
    icon: Lightbulb
  },
  {
    number: "02",
    title: "Agentic system design",
    body: "The project demonstrates how multiple AI roles can be organized into a structured operating system instead of being treated as one generic assistant. This makes the workflow more realistic for business use, where different perspectives, responsibilities, and outputs matter.",
    icon: Layers3
  },
  {
    number: "03",
    title: "Financial intelligence focus",
    body: "FinFlow is built around revenue, expense, invoice, campaign, and cash-flow context rather than general-purpose prompting. That makes it feel closer to a practical finance workflow product, with analysis that is more relevant to operating decisions and business review.",
    icon: TrendingUp
  },
  {
    number: "04",
    title: "Explainability and reviewability",
    body: "The system is designed so outputs can be inspected through routing logic, traceable execution, evaluation signals, and report structure. This is important because business users do not just want an answer; they want to understand how the answer was produced.",
    icon: ShieldCheck
  },
  {
    number: "05",
    title: "Demo-safe execution",
    body: "FinFlow can run in a controlled demo mode without exposing private business data or relying on unstable live behavior. That makes it suitable for recruiter demos, portfolio reviews, presentations, and safe product storytelling while still showing real system thinking.",
    icon: CheckCircle2
  },
  {
    number: "06",
    title: "Expandable foundation",
    body: "The current version already works as a strong proof-of-work foundation, but it is also designed to grow. It can naturally expand into deeper dashboards, richer evaluation metrics, memory, exports, and stronger model routing as the product evolves.",
    icon: Sparkles
  }
];

const roadmapItems = [
  {
    number: "01",
    title: "Board-ready exports",
    body: "Generate polished PDF reports with executive summaries, risks, recommendations, and appendix-style trace details."
  },
  {
    number: "02",
    title: "Stronger evaluation metrics",
    body: "Add scoring for factual grounding, completeness, risk coverage, and agent disagreement."
  },
  {
    number: "03",
    title: "Session memory",
    body: "Let FinFlow compare current uploads with previous analysis sessions and track how financial signals change over time."
  },
  {
    number: "04",
    title: "Local model support",
    body: "Add Ollama/local LLM mode for offline demos and privacy-sensitive workflows."
  },
  {
    number: "05",
    title: "Dashboard intelligence",
    body: "Add charts, KPIs, and visual financial summaries for revenue, cost, cash-flow, and campaign data."
  }
];

const heroBadges = ["Proof of Work", "Agentic AI", "Financial Intelligence", "Portfolio Product"];
const finalBadges = ["Product Thinking", "Agentic AI", "Financial Intelligence"];

export default function WhyThisMattersPage() {
  return (
    <div className="why-page text-white">
      <CursorSpotlightVideo src={WHY_VIDEO_SRC} />
      <div className="why-bg-overlay" aria-hidden="true" />
      <div className="why-bg-grid" aria-hidden="true" />

      <main className="why-content">
        <section className="why-hero-stage">
          <MissionPageNav className="why-nav" />

          <motion.header
            className="why-hero"
            initial={{ opacity: 0, y: 26, filter: "blur(14px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.78, ease: "easeOut" }}
          >
            <p className="eyebrow">Impact Board</p>
            <h1>Why This Project Matters</h1>
            <p>
              FinFlow is more than a finance demo. It is a proof-of-work project showing how uploaded business context can become structured, explainable, role-aware decision intelligence.
            </p>
            <motion.div
              className="why-hero-badges"
              initial="hidden"
              animate="show"
              variants={{ hidden: {}, show: { transition: { staggerChildren: 0.07, delayChildren: 0.22 } } }}
            >
              {heroBadges.map((badge) => (
                <motion.span key={badge} variants={{ hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } }}>
                  {badge}
                </motion.span>
              ))}
            </motion.div>
          </motion.header>
        </section>

        <BuilderIntentBridge />

        <ProofLayers />

        <section className="why-section">
          <div className="why-section-head why-section-head-right">
            <p className="eyebrow">Next Build Layer</p>
            <h2>What can be improved next</h2>
          </div>

          <motion.div
            className="why-roadmap"
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-120px" }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          >
            <div className="why-roadmap-line" aria-hidden="true">
              <span />
            </div>
            {roadmapItems.map((item, index) => (
              <motion.article
                className="why-roadmap-step"
                key={item.number}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: index * 0.07, duration: 0.42, ease: "easeOut" }}
              >
                <span>{item.number}</span>
                <h3>{item.title}</h3>
                <p>{item.body}</p>
              </motion.article>
            ))}
          </motion.div>
        </section>

        <motion.section
          className="why-final-strip"
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-120px" }}
          transition={{ duration: 0.6, ease: "easeOut" }}
        >
          <div>
            <p className="eyebrow">Portfolio Signal</p>
            <h2>What this project demonstrates</h2>
            <p>
              FinFlow shows the ability to combine AI workflow design, financial analysis thinking, frontend product design, backend routing, and safety-aware demo execution into one working system. It is built as a portfolio-grade product because it proves not only that the system can generate output, but that the output can be routed, inspected, evaluated, and presented professionally.
            </p>
          </div>
          <div className="why-final-badges">
            {finalBadges.map((badge) => (
              <span key={badge}>{badge}</span>
            ))}
          </div>
        </motion.section>
      </main>
    </div>
  );
}

function BuilderIntentBridge() {
  return (
    <motion.section
      className="why-intent-section"
      initial={{ opacity: 0, y: 28, filter: "blur(12px)" }}
      whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      viewport={{ once: true, margin: "-120px" }}
      transition={{ duration: 0.72, ease: "easeOut" }}
    >
      <div className="why-intent-copy">
        <p className="eyebrow">Builder Intent</p>
        <h2>The problem I wanted to solve</h2>
        <p>
          Most AI finance demos stop at <span>text generation</span>. I wanted to build something closer to a <span>working product</span>: a system where the <span>input is understood</span>, the <span>process is visible</span>, and the final output feels <span>useful enough for a real review</span>.
        </p>
        <b>FinFlow exists to make AI work feel structured, inspectable, and usable.</b>
      </div>

      <div className="why-intent-signal" aria-hidden="true">
        <svg className="intent-orbit-lines" viewBox="0 0 100 100" preserveAspectRatio="none">
          <line x1="50" y1="50" x2="32" y2="24" />
          <line x1="50" y1="50" x2="76" y2="48" />
          <line x1="50" y1="50" x2="33" y2="76" />
        </svg>
        <div className="intent-orbit-ring intent-orbit-ring-outer" />
        <div className="intent-orbit-ring intent-orbit-ring-inner" />
        <div className="intent-orbit-sweep" />
        <div className="intent-signal-core">
          <span />
        </div>
        <span className="intent-node intent-node-a">Understand</span>
        <span className="intent-node intent-node-b">Inspect</span>
        <span className="intent-node intent-node-c">Use</span>
      </div>
    </motion.section>
  );
}

function ProofLayers() {
  const railRef = useRef<HTMLDivElement | null>(null);
  const dragState = useRef({ active: false, startX: 0, scrollLeft: 0 });
  const activeIndexRef = useRef(0);
  const wheelState = useRef({ delta: 0, frame: 0 });
  const [activeIndex, setActiveIndex] = useState(0);

  const getClosestCardIndex = (rail: HTMLDivElement) => {
    const railCenter = rail.scrollLeft + rail.clientWidth / 2;
    let closestIndex = 0;
    let closestDistance = Number.POSITIVE_INFINITY;

    Array.from(rail.querySelectorAll<HTMLElement>("[data-proof-card]")).forEach((card, index) => {
      const cardCenter = card.offsetLeft + card.offsetWidth / 2;
      const distance = Math.abs(railCenter - cardCenter);
      if (distance < closestDistance) {
        closestDistance = distance;
        closestIndex = index;
      }
    });

    return closestIndex;
  };

  const updateActiveCard = () => {
    const rail = railRef.current;
    if (!rail) return;

    const closestIndex = getClosestCardIndex(rail);
    if (closestIndex !== activeIndexRef.current) {
      activeIndexRef.current = closestIndex;
      setActiveIndex(closestIndex);
    }
  };

  useEffect(() => {
    const rail = railRef.current;
    if (!rail) return;

    updateActiveCard();

    const handleScroll = () => window.requestAnimationFrame(updateActiveCard);
    const handleWheel = (event: WheelEvent) => {
      if (Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return;
      event.preventDefault();
      wheelState.current.delta += event.deltaY * 0.78;
      if (wheelState.current.frame) return;

      wheelState.current.frame = window.requestAnimationFrame(() => {
        rail.scrollLeft += wheelState.current.delta;
        wheelState.current.delta = 0;
        wheelState.current.frame = 0;
        updateActiveCard();
      });
    };

    rail.addEventListener("scroll", handleScroll, { passive: true });
    rail.addEventListener("wheel", handleWheel, { passive: false });
    window.addEventListener("resize", handleScroll);

    return () => {
      rail.removeEventListener("scroll", handleScroll);
      rail.removeEventListener("wheel", handleWheel);
      window.removeEventListener("resize", handleScroll);
      if (wheelState.current.frame) window.cancelAnimationFrame(wheelState.current.frame);
    };
  }, []);

  const scrollToCard = (index: number) => {
    const rail = railRef.current;
    const card = rail?.querySelectorAll<HTMLElement>("[data-proof-card]")[index];
    if (!rail || !card) return;

    const left = card.offsetLeft - (rail.clientWidth - card.offsetWidth) / 2;
    rail.scrollTo({ left, behavior: "smooth" });
    activeIndexRef.current = index;
    setActiveIndex(index);
  };

  const handlePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rail = railRef.current;
    if (!rail) return;
    dragState.current = { active: true, startX: event.clientX, scrollLeft: rail.scrollLeft };
    rail.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rail = railRef.current;
    if (!rail || !dragState.current.active) return;
    rail.scrollLeft = dragState.current.scrollLeft - (event.clientX - dragState.current.startX);
  };

  const stopDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rail = railRef.current;
    const wasDragging = dragState.current.active;
    dragState.current.active = false;
    if (rail?.hasPointerCapture(event.pointerId)) {
      rail.releasePointerCapture(event.pointerId);
    }
    if (rail && wasDragging) {
      scrollToCard(getClosestCardIndex(rail));
    }
  };

  return (
    <section className="why-section why-proof-section">
      <div className="why-section-head why-proof-head">
        <p className="eyebrow">Proof Layers</p>
        <h2>What FinFlow proves</h2>
        <p>Each card highlights a different reason FinFlow works as a portfolio-grade AI workflow product.</p>
      </div>

      <motion.div
        className="why-proof-rail-shell"
        initial={{ opacity: 0, y: 24 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-120px" }}
        transition={{ duration: 0.6, ease: "easeOut" }}
      >
        <div
          className="why-proof-rail"
          ref={railRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={stopDrag}
          onPointerCancel={stopDrag}
          onPointerLeave={stopDrag}
        >
          {proofPoints.map((point, index) => {
            const Icon = point.icon;
            const distance = Math.abs(activeIndex - index);
            const state = distance === 0 ? "active" : distance === 1 ? "near" : "far";
            return (
              <motion.article className={`why-proof-card ${state}`} data-proof-card key={point.number} onClick={() => scrollToCard(index)}>
                <div className="why-proof-card-head">
                  <span className="why-proof-marker">{point.number}</span>
                  <div>
                    <h3>{point.title}</h3>
                  </div>
                  <div className="why-proof-icon">
                    <Icon className="h-5 w-5" />
                  </div>
                </div>
                <div className="why-proof-card-body">
                  <p>{point.body}</p>
                </div>
              </motion.article>
            );
          })}
        </div>

        <div className="why-proof-controls" aria-label="Proof card navigation">
          {proofPoints.map((point, index) => (
            <button
              aria-label={`Show proof card ${point.number}: ${point.title}`}
              aria-current={activeIndex === index ? "true" : undefined}
              className={activeIndex === index ? "active" : ""}
              key={point.number}
              onClick={() => scrollToCard(index)}
              type="button"
            />
          ))}
        </div>
      </motion.div>
    </section>
  );
}

function CursorSpotlightVideo({ src }: { src: string }) {
  const revealRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const reveal = revealRef.current;
    if (!reveal) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const target = { x: window.innerWidth * 0.58, y: window.innerHeight * 0.42 };
    const smooth = { ...target };

    const applySpotlight = () => {
      reveal.style.setProperty("--spotlight-x", `${smooth.x}px`);
      reveal.style.setProperty("--spotlight-y", `${smooth.y}px`);
      reveal.style.setProperty("--spotlight-r", `${window.innerWidth < 768 ? 180 : SPOTLIGHT_R}px`);
    };

    const handlePointerMove = (event: PointerEvent) => {
      target.x = event.clientX;
      target.y = event.clientY;
    };

    const tick = () => {
      smooth.x += (target.x - smooth.x) * 0.12;
      smooth.y += (target.y - smooth.y) * 0.12;
      applySpotlight();
      frame = window.requestAnimationFrame(tick);
    };

    applySpotlight();
    if (!reducedMotion) {
      window.addEventListener("pointermove", handlePointerMove);
      frame = window.requestAnimationFrame(tick);
    }

    return () => {
      window.removeEventListener("pointermove", handlePointerMove);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div className="why-video-stack" aria-hidden="true">
      <video className="why-bg-video" src={src} muted autoPlay loop playsInline preload="metadata" />
      <div className="why-reveal-layer" ref={revealRef}>
        <video className="why-reveal-video" src={src} muted autoPlay loop playsInline preload="metadata" />
      </div>
    </div>
  );
}
