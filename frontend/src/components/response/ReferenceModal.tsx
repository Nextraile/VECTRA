import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";
import { X } from "lucide-react";

import type { Reference } from "@/types/api";

gsap.registerPlugin(useGSAP);

interface ReferenceModalProps {
  references: Reference[];
  onClose: () => void;
}

export default function ReferenceModal({
  references,
  onClose,
}: ReferenceModalProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const closingRef = useRef(false);

  const handleClose = () => {
    if (closingRef.current) return;
    closingRef.current = true;

    gsap
      .timeline({ onComplete: onClose })
      .to(panelRef.current, {
        autoAlpha: 0,
        y: 12,
        scale: 0.98,
        duration: 0.2,
        ease: "power2.in",
      })
      .to(rootRef.current, { autoAlpha: 0, duration: 0.2 }, "<");
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") handleClose();
    };

    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useGSAP(() => {
    gsap
      .timeline()
      .fromTo(
        rootRef.current,
        { autoAlpha: 0 },
        { autoAlpha: 1, duration: 0.25, ease: "power2.out" }
      )
      .fromTo(
        panelRef.current,
        { y: 16, scale: 0.97 },
        { y: 0, scale: 1, duration: 0.45, ease: "power3.out" },
        "-=0.1"
      )
      .fromTo(
        ".reference-modal__item",
        { autoAlpha: 0, y: 12 },
        { autoAlpha: 1, y: 0, duration: 0.35, stagger: 0.06, ease: "power2.out" },
        "-=0.25"
      );
  }, { scope: rootRef });

  return createPortal(
    <div
      ref={rootRef}
      className="reference-modal"
      role="dialog"
      aria-modal="true"
      aria-label="Answer references"
      onClick={(event) => {
        if (event.target === event.currentTarget) handleClose();
      }}
    >
      <div ref={panelRef} className="reference-modal__panel">
        <header className="reference-modal__header">
          <div>
            <span className="reference-modal__eyebrow">REFERENCES</span>

            <h2 className="reference-modal__title">
              Answer based on {references.length} data
            </h2>
          </div>

          <button
            type="button"
            className="reference-modal__close"
            aria-label="Close references"
            onClick={handleClose}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <ul className="reference-modal__list">
          {references.map((reference, index) => (
            <li
              key={`${reference.source}-${index}`}
              className="reference-modal__item"
            >
              <span className="reference-modal__index">
                {String(index + 1).padStart(2, "0")}
              </span>

              <div className="reference-modal__body">
                <h3 className="reference-modal__question">
                  {reference.question}
                </h3>

                <p className="reference-modal__answer">
                  {reference.answer}
                </p>

                {reference.image && (
                  <img
                    className="reference-modal__image"
                    src={reference.image}
                    alt={`Gambar referensi: ${reference.question}`}
                    loading="lazy"
                  />
                )}

                {reference.link?.length > 0 && (
                  <ul className="reference-modal__links">
                    {reference.link.map((url, linkIndex) => (
                      <li key={`${url}-${linkIndex}`}>
                        <a href={url} target="_blank" rel="noreferrer">
                          {url}
                        </a>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>,
    document.body
  );
}
