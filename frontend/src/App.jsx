
import { useEffect, useRef, useState } from "react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";

function App() {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  useEffect(() => {
    const checkAuthentication = async () => {
      try {
        const response = await fetch(API_BASE + "/auth/me", {
          method: "GET",
          credentials: "include",
        });

        if (response.ok) {
          const data = await response.json();
          setUser(data.user);
        }
      } catch (err) {
        console.error("AUTH CHECK ERROR:", err);
      } finally {
        setAuthLoading(false);
      }
    };

    checkAuthentication();
  }, []);

  const handleLogout = async () => {
    try {
      await fetch(API_BASE + "/auth/logout", {
        method: "POST",
        credentials: "include",
      });
    } catch (err) {
      console.error("LOGOUT ERROR:", err);
    } finally {
      setUser(null);
      setSessionId("");
      setConversation([]);
      setCurrentResponse(null);
      setEvaluation(null);
      setFounderMessage("");
      setStartupDomain("");
      setError("");
      setScreen("welcome");
    }
  };

  const [founderMessage, setFounderMessage] = useState("");
  const [currentResponse, setCurrentResponse] = useState(null);
  const [conversation, setConversation] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [loading, setLoading] = useState(false);
  const [evaluation, setEvaluation] = useState(null);
  const [error, setError] = useState("");
  const [screen, setScreen] = useState("welcome");
  const [startupDomain, setStartupDomain] = useState("");
  const [isListening, setIsListening] = useState(false);

  /* =========================================================
     START BOARDROOM
     ========================================================= */

  const startBoardroom = async () => {
    if (!startupDomain) {
      setError("Please select your startup domain first.");
      return;
    }

    if (!founderMessage.trim()) {
      setError("Please enter your startup idea first.");
      return;
    }

    setLoading(true);
    setError("");
    setConversation([]);
    setCurrentResponse(null);
    setEvaluation(null);

    try {
      const response = await fetch(
        API_BASE + "/api/boardroom/start",
        {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            founder_message: founderMessage.trim(),
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to start Boardroom."
        );
      }

      console.log("START RESPONSE:", data);

      setSessionId(data.session_id);
      setCurrentResponse(data);
      setScreen("boardroom");

      setConversation([
        {
          role: "founder",
          content: founderMessage.trim(),
        },
        {
          role: data.agent || "moderator",
          content: data.response || "",
        },
      ]);

      setFounderMessage("");

    } catch (err) {
      console.error("START ERROR:", err);

      setError(
        err.message ||
          "Could not connect to the Boardroom backend."
      );

    } finally {
      setLoading(false);
    }
  };


  /* =========================================================
     RESPOND TO BOARDROOM
     ========================================================= */

  const respondToBoardroom = async () => {
    if (!founderMessage.trim()) {
      setError("Please enter your response.");
      return;
    }

    if (!sessionId) {
      setError("No active boardroom session.");
      return;
    }

    setLoading(true);
    setError("");

    const founderResponse =
      founderMessage.trim();

    try {
      const response = await fetch(
        API_BASE + "/api/boardroom/respond",
        {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            session_id: sessionId,
            founder_message: founderResponse,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to send response."
        );
      }

      console.log(
        "BOARDROOM RESPONSE:",
        data
      );

      setCurrentResponse(data);

      /* -----------------------------------------
         Add conversation messages
         ----------------------------------------- */

      setConversation((previous) => [
        ...previous,
        {
          role: "founder",
          content: founderResponse,
        },
        {
          role: data.agent || "moderator",
          content: data.response || "",
        },
      ]);


      /* -----------------------------------------
         FINAL EVALUATION

         The backend returns the evaluation
         directly when completed === true.

         NO SECOND API CALL.
         ----------------------------------------- */

      if (data.completed === true) {

        console.log(
          "SESSION COMPLETED"
        );

        if (data.evaluation) {

          console.log(
            "FINAL EVALUATION:",
            data.evaluation
          );

          setEvaluation(
            data.evaluation
          );

        } else {

          console.error(
            "Session completed but evaluation is missing:",
            data
          );

          setError(
            "The Boardroom completed, but no final evaluation was returned by the backend."
          );
        }
      }

      setFounderMessage("");

    } catch (err) {

      console.error(
        "RESPOND ERROR:",
        err
      );

      setError(
        err.message ||
          "Could not send your response."
      );

    } finally {
      setLoading(false);
    }
  };


  /* =========================================================
     VOICE INPUT / OUTPUT
     ========================================================= */

  const recognitionRef = useRef(null);
  const isListeningRef = useRef(false);
  const voiceBaseTextRef = useRef("");
  const voiceFinalTextRef = useRef("");
  const voiceRestartTimerRef = useRef(null);

  const toggleVoiceInput = () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setError(
        "Voice input is not supported in this browser. Please use Google Chrome."
      );
      return;
    }

    // Clicking while listening stops the current voice session.
    if (isListeningRef.current) {
      isListeningRef.current = false;
      setIsListening(false);

      if (voiceRestartTimerRef.current) {
        clearTimeout(voiceRestartTimerRef.current);
        voiceRestartTimerRef.current = null;
      }

      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
      return;
    }

    voiceBaseTextRef.current = founderMessage.trim();
    voiceFinalTextRef.current = "";
    isListeningRef.current = true;
    setIsListening(true);
    setError("");

    const startRecognition = () => {
      if (!isListeningRef.current) return;

      const recognition = new SpeechRecognition();
      recognition.lang = "en-IN";
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => {
        setIsListening(true);
      };

      recognition.onresult = (event) => {
        let interimTranscript = "";

        for (let i = event.resultIndex; i < event.results.length; i++) {
          const transcript = event.results[i][0].transcript;

          if (event.results[i].isFinal) {
            voiceFinalTextRef.current += `${transcript} `;
          } else {
            interimTranscript += transcript;
          }
        }

        const finalText = voiceFinalTextRef.current.trim();
        const speechText = `${finalText} ${interimTranscript}`.trim();

        setFounderMessage(
          [voiceBaseTextRef.current, speechText]
            .filter(Boolean)
            .join(" ")
            .trim()
        );
      };

      recognition.onerror = (event) => {
        console.error("VOICE INPUT ERROR:", event.error);

        if (
          event.error === "not-allowed" ||
          event.error === "service-not-allowed"
        ) {
          isListeningRef.current = false;
          setIsListening(false);
          setError(
            "Microphone access was blocked. Please allow microphone access in Chrome and try again."
          );
        } else if (
          event.error !== "no-speech" &&
          event.error !== "aborted" &&
          event.error !== "network"
        ) {
          setError("Voice input could not be completed. Please try again.");
        }
      };

      recognition.onend = () => {
        if (!isListeningRef.current) {
          setIsListening(false);
          return;
        }

        // Chrome may end recognition after a pause. Start a fresh recognition
        // instance so the user can continue speaking without losing text.
        voiceRestartTimerRef.current = setTimeout(() => {
          voiceRestartTimerRef.current = null;
          startRecognition();
        }, 300);
      };

      recognitionRef.current = recognition;

      try {
        recognition.start();
      } catch (err) {
        console.error("VOICE START ERROR:", err);

        // A transient InvalidStateError can occur during an automatic restart.
        // Let onend/restart handle it while the user is still listening.
      }
    };

    startRecognition();
  };

  const speakText = (text) => {
    if (!text || !window.speechSynthesis) {
      setError("Voice playback is not supported in this browser.");
      return;
    }

    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-IN";
    utterance.rate = 1;
    utterance.pitch = 1;

    window.speechSynthesis.speak(utterance);
  };

  /* =========================================================
     SCREEN NAVIGATION
     ========================================================= */

  const selectDomain = (domain) => {
    setStartupDomain(domain);
    setError("");
  };

  /* =========================================================
     SUBMIT MESSAGE
     ========================================================= */

  const submitMessage = () => {

    if (loading) {
      return;
    }

    if (!sessionId) {
      startBoardroom();
    } else {
      respondToBoardroom();
    }
  };



  /* =========================================================
     DOWNLOAD FINAL REPORT
     ========================================================= */

  const downloadReport = async () => {
    if (!sessionId || !evaluation) {
      setError("The final evaluation is not ready yet.");
      return;
    }

    try {
      setError("");

      const response = await fetch(
        `${API_BASE}/api/boardroom/report/${sessionId}`,
        {
          method: "GET",
          credentials: "include",
        }
      );

      const contentType =
        response.headers.get("content-type") || "";

      if (!response.ok) {
        let message = "Could not generate the Boardroom report.";

        if (contentType.includes("application/json")) {
          const data = await response.json().catch(() => ({}));
          message = data.detail || message;
        } else {
          const text = await response.text().catch(() => "");
          if (text) {
            message = text;
          }
        }

        throw new Error(message);
      }

      if (!contentType.includes("application/pdf")) {
        throw new Error("The backend did not return a PDF report.");
      }

      const blob = await response.blob();

      if (!blob || blob.size === 0) {
        throw new Error("The generated PDF is empty.");
      }

      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = `Boardroom_AI_Report_${sessionId.slice(0, 8)}.pdf`;

      document.body.appendChild(link);
      link.click();
      link.remove();

      setTimeout(() => {
        window.URL.revokeObjectURL(url);
      }, 1000);
    } catch (err) {
      console.error("REPORT DOWNLOAD ERROR:", err);
      setError(
        err.message || "Could not download the final report."
      );
    }
  };

  /* =========================================================
     MAIN UI
     ========================================================= */

  if (authLoading) {
    return (
      <div className="app onboarding-screen">
        <div className="onboarding-content welcome-content">
          <div className="onboarding-mark">◈</div>
          <h1>Boardroom AI</h1>
          <p>Checking authentication...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="app onboarding-screen">
        <div className="onboarding-content welcome-content">
          <div className="onboarding-mark">◈</div>
          <div className="section-label">PROMPT-DRIVEN MULTI-AGENT EVALUATION</div>
          <h1>Welcome to Boardroom AI</h1>
          <p>
            Where your startup meets intelligent scrutiny. Prepare your idea
            for an AI-powered boardroom with specialized Moderator, Investor,
            and CTO perspectives.
          </p>
          <button
            className="onboarding-button"
            onClick={() => {
              window.location.href = API_BASE + "/auth/google";
            }}
          >
            Continue with Google →
          </button>
        </div>
      </div>
    );
  }

  if (screen === "welcome") {
    return (
      <div className="app onboarding-screen">
        <div className="onboarding-content welcome-content">
          <div className="onboarding-mark">◈</div>
          <div className="section-label">PROMPT-DRIVEN MULTI-AGENT EVALUATION</div>
          <h1>Welcome to Boardroom AI</h1>
          <p>
            Where your startup meets intelligent scrutiny. Prepare your idea
            for an AI-powered boardroom with specialized Moderator, Investor,
            and CTO perspectives.
          </p>
          <button
            className="onboarding-button"
            onClick={() => {
              setError("");
              setScreen("domain");
            }}
          >
            Enter the Boardroom →
          </button>
        </div>
      </div>
    );
  }

  if (screen === "domain") {
    const domains = [
      ["AI / ML", "Artificial intelligence and machine learning"],
      ["FinTech", "Financial technology and digital finance"],
      ["HealthTech", "Healthcare and medical technology"],
      ["EdTech", "Education and learning technology"],
      ["E-Commerce", "Online commerce and marketplaces"],
      ["SaaS", "Software as a service"],
      ["Cybersecurity", "Security, privacy and cyber defense"],
      ["CleanTech", "Climate, energy and sustainability"],
      ["Other", "Another startup domain"],
    ];

    return (
      <div className="app onboarding-screen">
        <div className="onboarding-content domain-content">
          <div className="section-label">STARTUP PROFILE</div>
          <h1>Select your startup domain</h1>
          <p>
            Choose the domain that best describes your startup. The board will
            use this context to provide more relevant questions and evaluation.
          </p>

          <div className="domain-grid">
            {domains.map(([name, description]) => (
              <button
                key={name}
                className={`domain-card ${
                  startupDomain === name ? "selected" : ""
                }`}
                onClick={() => selectDomain(name)}
              >
                <strong>{name}</strong>
                <span>{description}</span>
              </button>
            ))}
          </div>

          {error && <p className="error">{error}</p>}

          <button
            className="onboarding-button"
            disabled={!startupDomain}
            onClick={() => {
              setError("");
              setScreen("pitch");
            }}
          >
            Continue →
          </button>
        </div>
      </div>
    );
  }

  if (screen === "pitch" && !sessionId) {
    return (
      <div className="app">
        <header className="header">
          <div>
            <h1>◈ BOARDROOM AI</h1>
            <p>AI-powered startup evaluation</p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
            {user && (
              <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                {user.picture && (
                  <img
                    src={user.picture}
                    alt={user.name || "User"}
                    style={{
                      width: "34px",
                      height: "34px",
                      borderRadius: "50%",
                      objectFit: "cover",
                    }}
                  />
                )}
                <span style={{ fontSize: "14px" }}>
                  {user.name || user.email}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  style={{
                    padding: "7px 12px",
                    cursor: "pointer",
                    borderRadius: "6px",
                    border: "1px solid rgba(255,255,255,0.2)",
                    background: "transparent",
                    color: "inherit",
                  }}
                >
                  Logout
                </button>
              </div>
            )}
            <div className="status">
              <span className="status-dot"></span>
              ONLINE
            </div>
          </div>
        </header>

        <main className="container onboarding-pitch-container">
          <section className="pitch-section">
            <div className="section-label">FOUNDING STAGE</div>
            <div className="selected-domain">
              DOMAIN <strong>{startupDomain}</strong>
            </div>
            <h2>Present your startup.</h2>
            <p className="description">
              Tell the board what problem you are solving, who it is for, how
              your solution works, and why it is different. You can type or
              speak your pitch.
            </p>

            <div className="voice-textarea-wrap">
              <textarea
                value={founderMessage}
                onChange={(e) => setFounderMessage(e.target.value)}
                placeholder="Example: We are building an AI platform that helps students track assignments and receive reminders..."
                disabled={loading}
              />
              <button
                type="button"
                className={`voice-button ${isListening ? "listening" : ""}`}
                onClick={toggleVoiceInput}
                disabled={loading}
                title="Speak your pitch"
              >
                {isListening ? "● Listening..." : "🎙 Speak"}
              </button>
            </div>

            <button
              onClick={startBoardroom}
              disabled={loading || !founderMessage.trim()}
            >
              {loading ? "Board is thinking..." : "Enter Boardroom →"}
            </button>

            {error && <p className="error">{error}</p>}
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="app">

      {/* =====================================================
          HEADER
          ===================================================== */}

      <header className="header">

        <div>

          <h1>
            ◈ BOARDROOM AI
          </h1>

          <p>
            AI-powered startup evaluation
          </p>

        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
          {user && (
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              {user.picture && (
                <img
                  src={user.picture}
                  alt={user.name || "User"}
                  style={{
                    width: "34px",
                    height: "34px",
                    borderRadius: "50%",
                    objectFit: "cover",
                  }}
                />
              )}
              <span style={{ fontSize: "14px" }}>
                {user.name || user.email}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                style={{
                  padding: "7px 12px",
                  cursor: "pointer",
                  borderRadius: "6px",
                  border: "1px solid rgba(255,255,255,0.2)",
                  background: "transparent",
                  color: "inherit",
                }}
              >
                Logout
              </button>
            </div>
          )}

          <div className="status">
            <span className="status-dot"></span>
            ONLINE
          </div>
        </div>

      </header>


      {/* =====================================================
          MAIN CONTAINER
          ===================================================== */}

      <main className="container">

        {/* ===================================================
            FOUNDER PITCH
            =================================================== */}

        <section className="pitch-section">

          <div className="section-label">
            FOUNDER PITCH
          </div>

          <h2>

            {!sessionId
              ? "Present your startup"
              : "Continue the discussion"}

          </h2>

          <p className="description">

            {!sessionId
              ? "Tell the board about your startup idea and let our AI specialists evaluate it from multiple perspectives."
              : "Answer the board member's question to continue the evaluation."}

          </p>

          <div className="voice-textarea-wrap">
            <textarea
              value={founderMessage}
              onChange={(e) =>
                setFounderMessage(
                  e.target.value
                )
              }
              placeholder={
                !sessionId
                  ? "Example: We are building an AI platform that helps students track assignments and receive reminders..."
                  : "Type your answer to the board member..."
              }
              disabled={loading}
            />
            <button
              type="button"
              className={`voice-button ${isListening ? "listening" : ""}`}
              onClick={toggleVoiceInput}
              disabled={loading}
              title="Speak your response"
            >
              {isListening ? "● Listening..." : "🎙 Speak"}
            </button>
          </div>

          <button
            onClick={submitMessage}
            disabled={loading}
          >

            {loading
              ? "Board is thinking..."
              : !sessionId
              ? "Start Boardroom →"
              : "Send Response →"}

          </button>

          {error && (
            <p className="error">
              {error}
            </p>
          )}

        </section>


        {/* ===================================================
            BOARDROOM DISCUSSION
            =================================================== */}

        <section className="board-section">

          <div className="section-label">
            BOARDROOM DISCUSSION
          </div>


          {!currentResponse &&
            !loading && (

              <div className="empty-state">

                <div className="empty-icon">
                  ◎
                </div>

                <h3>
                  Awaiting your pitch
                </h3>

                <p>
                  Start the boardroom to begin
                  the interactive evaluation.
                </p>

              </div>

            )}


          {loading && (

            <div className="loading-state">

              <div className="loader"></div>

              <h3>
                Boardroom in session...
              </h3>

              <p>
                The AI board member is thinking
                about your response.
              </p>

            </div>

          )}


          {conversation.length > 0 &&
            !loading && (

              <div className="responses">

                {conversation.map(
                  (message, index) => (

                    <ConversationMessage
                      key={index}
                      role={message.role}
                      text={message.content}
                    />

                  )
                )}

              </div>

            )}

        </section>


        {/* ===================================================
            FINAL EVALUATION

            This is rendered independently from the
            boardroom conversation.
            =================================================== */}

        {evaluation && (

          <FinalEvaluation
            evaluation={evaluation}
            onDownloadReport={downloadReport}
          />

        )}

      </main>

    </div>
  );
}


/* =========================================================
   CONVERSATION MESSAGE
   ========================================================= */

function ConversationMessage({
  role,
  text,
}) {

  const isFounder =
    role === "founder";


  const displayRole =
    isFounder
      ? "FOUNDER"
      : String(
          role || "AI BOARD MEMBER"
        ).toUpperCase();


  let icon = "A";

  if (isFounder) {
    icon = "F";
  } else if (role === "moderator") {
    icon = "M";
  } else if (role === "investor") {
    icon = "I";
  } else if (role === "cto") {
    icon = "C";
  }


  return (

    <div
      className={`agent-card ${role}`}
    >

      <div className="agent-header">

        <div className="agent-icon">
          {icon}
        </div>

        <div>

          <h3>
            {displayRole}
          </h3>

          <span>

            {isFounder
              ? "STARTUP FOUNDER"
              : "AI BOARD MEMBER"}

          </span>

        </div>

      </div>


      <div className="agent-response">
        <span>{text}</span>
        {!isFounder && text && (
          <button
            type="button"
            className="speak-button"
            onClick={() => window.speechSynthesis && (() => {
              window.speechSynthesis.cancel();
              const utterance = new SpeechSynthesisUtterance(text);
              utterance.lang = "en-IN";
              utterance.rate = 1;
              window.speechSynthesis.speak(utterance);
            })()}
            title="Listen to this question"
          >
            🔊 Listen
          </button>
        )}
      </div>

    </div>

  );
}


/* =========================================================
   FINAL EVALUATION
   ========================================================= */

function FinalEvaluation({
  evaluation,
  onDownloadReport,
}) {
  if (!evaluation) {
    return null;
  }

  const categories = [
    { key: "market_potential", label: "Market Potential" },
    { key: "customer_validation", label: "Customer Validation" },
    { key: "business_model_strength", label: "Business Model Strength" },
    { key: "competitive_position", label: "Competitive Position" },
    { key: "technical_feasibility", label: "Technical Feasibility" },
    { key: "scalability", label: "Scalability" },
    { key: "technical_risk_management", label: "Technical Risk Management" },
    { key: "evidence_strength", label: "Evidence Strength" },
  ];

  return (
    <section className="evaluation-section">
      <div className="section-label">FINAL EVALUATION</div>

      <h2>Boardroom Verdict</h2>

      <div className="overall-score">
        <div>
          <span>INVESTMENT READINESS</span>
          <strong>{evaluation.investment_readiness ?? "—"}</strong>
          <small>/ 100</small>
        </div>
      </div>

      <div className="score-grid">
        {categories.map((category) => {
          const data = evaluation[category.key];

          return (
            <div className="score-card" key={category.key}>
              <span>{category.label}</span>
              <strong>{data?.score ?? "—"}</strong>
              <small>/100</small>
            </div>
          );
        })}
      </div>

      <div
        className="investment-decision"
        style={{
          marginTop: "18px",
          padding: "20px",
          borderRadius: "12px",
          textAlign: "center",
          border: "1px solid rgba(139,92,246,0.6)",
          background: "rgba(139,92,246,0.06)",
        }}
      >
        <h3>Investment Decision</h3>
        <strong>{evaluation.investment_decision || "—"}</strong>
      </div>

      <div className="category-analysis">
        {categories.map((category) => {
          const data = evaluation[category.key];

          if (!data) {
            return null;
          }

          const confidence = String(
            data.confidence || "UNKNOWN"
          ).toUpperCase();

          return (
            <div className="evaluation-list" key={category.key}>
              <div className="evaluation-category-header">
                <h3>{category.label}</h3>
                <span
                  className={`confidence ${confidence.toLowerCase()}`}
                >
                  {confidence} CONFIDENCE
                </span>
              </div>

              <div className="evidence-block">
                <h4>Supporting Evidence</h4>
                <ul>
                  {Array.isArray(data.supporting_evidence) &&
                  data.supporting_evidence.length > 0 ? (
                    data.supporting_evidence.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))
                  ) : (
                    <li>No substantial supporting evidence was provided.</li>
                  )}
                </ul>
              </div>

              <div className="evidence-block">
                <h4>Missing Evidence</h4>
                <ul>
                  {Array.isArray(data.missing_evidence) &&
                  data.missing_evidence.length > 0 ? (
                    data.missing_evidence.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))
                  ) : (
                    <li>No major evidence gaps identified.</li>
                  )}
                </ul>
              </div>
            </div>
          );
        })}
      </div>

      <div className="evaluation-list">
        <h3>Key Strengths</h3>
        <ul>
          {Array.isArray(evaluation.strengths) &&
          evaluation.strengths.length > 0 ? (
            evaluation.strengths.map((strength, index) => (
              <li key={index}>{strength}</li>
            ))
          ) : (
            <li>No strengths were returned.</li>
          )}
        </ul>
      </div>

      <div className="evaluation-list">
        <h3>Key Risks</h3>
        <ul>
          {Array.isArray(evaluation.risks) &&
          evaluation.risks.length > 0 ? (
            evaluation.risks.map((risk, index) => (
              <li key={index}>{risk}</li>
            ))
          ) : (
            <li>No major risks were returned.</li>
          )}
        </ul>
      </div>

      <div className="evaluation-list">
        <h3>Recommendations</h3>
        <ul>
          {Array.isArray(evaluation.recommendations) &&
          evaluation.recommendations.length > 0 ? (
            evaluation.recommendations.map((recommendation, index) => (
              <li key={index}>{recommendation}</li>
            ))
          ) : (
            <li>No recommendations were returned.</li>
          )}
        </ul>
      </div>

      <div className="verdict">
        <h3>Final Verdict</h3>
        <p>
          {evaluation.final_verdict ||
            "No final verdict was returned."}
        </p>
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "center",
          marginTop: "24px",
        }}
      >
        <button
          type="button"
          onClick={onDownloadReport}
          style={{
            padding: "12px 20px",
            borderRadius: "8px",
            border: "1px solid rgba(255,255,255,0.16)",
            cursor: "pointer",
            fontWeight: 600,
          }}
        >
          ↓ Download Full Boardroom Report
        </button>
      </div>
    </section>
  );
}

export default App;
