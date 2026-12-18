import React, { useState } from "react";
import BentoCard from "../components/BentoCard";

export default function ContactPage({ onOpenDemo }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [topic, setTopic] = useState("Project Review");
  const [message, setMessage] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!name.trim() || !email.trim() || !message.trim()) {
      setError("Please fill out your name, email, and message.");
      return;
    }
    setError("");
    setSubmitted(true);
  };

  return (
    <div className="bento-grid">
      <BentoCard spanClass="bento-span-5" disableTilt>
        <span className="card-kicker mono">Reviewer Contact</span>
        <h1 className="page-heading">Notes &amp; questions</h1>
        <p className="page-lead">
          For project reviewers, evaluators, and visitors reviewing the Polymorphic Intelligence
          architecture.
        </p>

        <div className="contact-meta-list">
          <div className="contact-meta-item">
            <span className="card-kicker mono">Interactive Workspace</span>
            <p className="card-body">
              Prefer testing live routing behavior directly? Open the Console to try presets,
              inspect complexity vectors, and check real logs.
            </p>
          </div>
          <div>
            <button type="button" onClick={onOpenDemo} className="site-btn-secondary">
              Open Live Console
            </button>
          </div>
        </div>
      </BentoCard>

      <BentoCard spanClass="bento-span-7" disableTilt>
        {submitted ? (
          <div className="contact-success" role="status">
            <span className="card-kicker mono">Recorded Locally</span>
            <h2 className="card-title">Thank you, {name.trim()}.</h2>
            <p className="card-body">
              Your note under <strong>{topic}</strong> was captured locally in this browser session.
            </p>
            <button
              type="button"
              onClick={() => {
                setSubmitted(false);
                setName("");
                setEmail("");
                setMessage("");
              }}
              className="site-btn-primary"
            >
              Send another note
            </button>
          </div>
        ) : (
          <form className="contact-form" onSubmit={handleSubmit} noValidate>
            <h2 className="card-title">Send feedback</h2>
            {error && (
              <div className="contact-error" role="alert">
                {error}
              </div>
            )}

            <div className="form-row-two">
              <label className="form-field">
                <span className="form-label">Name</span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your name"
                  required
                  className="site-input"
                />
              </label>

              <label className="form-field">
                <span className="form-label">Email</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@domain.com"
                  required
                  className="site-input"
                />
              </label>
            </div>

            <label className="form-field">
              <span className="form-label">Topic</span>
              <select
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                className="site-input"
              >
                <option value="Project Review">Project Review</option>
                <option value="Privacy & Security Audit">Privacy &amp; Security Audit</option>
                <option value="Benchmark Questions">Benchmark Questions</option>
                <option value="General Inquiry">General Inquiry</option>
              </select>
            </label>

            <label className="form-field">
              <span className="form-label">Message</span>
              <textarea
                rows={4}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Write a short question or evaluation note..."
                required
                className="site-input site-textarea"
              />
            </label>

            <div className="contact-actions">
              <button type="submit" className="site-btn-primary">
                Send message
              </button>
            </div>
          </form>
        )}
      </BentoCard>
    </div>
  );
}
