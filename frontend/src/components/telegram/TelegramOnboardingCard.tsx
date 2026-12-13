import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  Link2,
  Loader2,
  RefreshCw,
  Send,
  Unlink,
} from "lucide-react";
import { ApiError, notificationsApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import type {
  NotificationPreference,
  TelegramLinkTokenResponse,
} from "@/types/notifications";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

type ConnectionState =
  | "not_connected"
  | "connecting"
  | "waiting"
  | "connected"
  | "failed"
  | "expired";

interface TelegramOnboardingCardProps {
  pref?: NotificationPreference;
  welcomeMode?: boolean;
  onDoLater?: () => void;
  onConnected?: () => void;
}

function TelegramMark({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <circle cx="12" cy="12" r="11" fill="#229ED9" />
      <path
        d="M17.3 7.6L15.1 17.5C14.95 18.2 14.55 18.37 13.98 18.04L10.88 15.75L9.38 17.2C9.22 17.36 9.08 17.5 8.76 17.5L8.98 14.34L14.74 9.14C14.99 8.92 14.68 8.79 14.35 9.01L7.23 13.49L4.16 12.53C3.49 12.32 3.48 11.86 4.3 11.54L16.31 6.91C16.87 6.71 17.36 7.05 17.3 7.6Z"
        fill="white"
      />
    </svg>
  );
}

export function TelegramOnboardingCard({
  pref,
  welcomeMode = false,
  onDoLater,
  onConnected,
}: TelegramOnboardingCardProps) {
  const queryClient = useQueryClient();
  const [issuedToken, setIssuedToken] =
    useState<TelegramLinkTokenResponse | null>(null);
  const [justConnected, setJustConnected] = useState(false);
  const [expired, setExpired] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "ok" | "err";
    text: string;
  } | null>(null);

  const botUsername = (
    issuedToken?.bot_username ||
    pref?.bot_username ||
    "KiranaIQ_Omkulkarni_bot"
  )
    .replace(/^@/, "")
    .trim();

  const deepLinkUrl =
    issuedToken?.deep_link_url ||
    (issuedToken?.verification_token
      ? `https://t.me/${botUsername}?start=${encodeURIComponent(
          issuedToken.verification_token,
        )}`
      : null);

  const botOpenUrl = `https://t.me/${botUsername}`;

  const issueTokenMut = useMutation({
    mutationFn: notificationsApi.generateTelegramLinkToken,
    onSuccess: (tok) => {
      setIssuedToken(tok);
      setExpired(false);
      setJustConnected(false);
      const targetBot = (tok.bot_username || botUsername)
        .replace(/^@/, "")
        .trim();
      const targetUrl =
        tok.deep_link_url ||
        `https://t.me/${targetBot}?start=${encodeURIComponent(
          tok.verification_token,
        )}`;
      try {
        window.open(targetUrl, "_blank", "noopener,noreferrer");
      } catch {
        // Ignore popup restrictions; fallback link and /start command remain visible
      }
      setFeedback({
        tone: "ok",
        text: `Verification token generated. Send the /start command to @${targetBot} before expiry.`,
      });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text:
          err instanceof ApiError
            ? err.message
            : "Could not generate Telegram verification token.",
      });
    },
  });

  const verifyUpdatesMut = useMutation({
    mutationFn: notificationsApi.verifyTelegramUpdates,
    onSuccess: (res) => {
      if (res.linked) {
        setJustConnected(true);
        setIssuedToken(null);
        setExpired(false);
        setFeedback({
          tone: "ok",
          text: res.message || "Telegram Connected Successfully!",
        });
        void queryClient.invalidateQueries({
          queryKey: ["notification-preferences"],
        });
        void queryClient.invalidateQueries({
          queryKey: ["dashboard-overview"],
        });
        onConnected?.();
      } else {
        setFeedback({ tone: "ok", text: res.message });
      }
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text:
          err instanceof ApiError
            ? err.message
            : "Could not verify Telegram bot updates.",
      });
    },
  });

  const unlinkMut = useMutation({
    mutationFn: notificationsApi.unlinkTelegram,
    onSuccess: () => {
      setIssuedToken(null);
      setJustConnected(false);
      setExpired(false);
      setFeedback({ tone: "ok", text: "Telegram account disconnected." });
      void queryClient.invalidateQueries({
        queryKey: ["notification-preferences"],
      });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text:
          err instanceof ApiError
            ? err.message
            : "Could not disconnect Telegram.",
      });
    },
  });

  const testMut = useMutation({
    mutationFn: notificationsApi.sendTest,
    onSuccess: (res) => {
      setFeedback({
        tone: res.delivered ? "ok" : "err",
        text: res.message,
      });
      void queryClient.invalidateQueries({ queryKey: ["notification-logs"] });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text:
          err instanceof ApiError
            ? err.message
            : "Failed to send test notification.",
      });
    },
  });

  // Automatically poll for Telegram confirmation while waiting on an issued token
  useEffect(() => {
    if (!issuedToken || pref?.telegram_connected) return;

    const expiryMs = new Date(issuedToken.expires_at).getTime();
    if (Number.isFinite(expiryMs) && Date.now() >= expiryMs) {
      setExpired(true);
      setIssuedToken(null);
      return;
    }

    const timer = window.setInterval(async () => {
      if (Number.isFinite(expiryMs) && Date.now() >= expiryMs) {
        setExpired(true);
        setIssuedToken(null);
        return;
      }
      try {
        const res = await notificationsApi.verifyTelegramUpdates();
        if (res.linked) {
          setJustConnected(true);
          setIssuedToken(null);
          setExpired(false);
          setFeedback({
            tone: "ok",
            text: "Telegram Connected Successfully!",
          });
          await queryClient.invalidateQueries({
            queryKey: ["notification-preferences"],
          });
          onConnected?.();
        }
      } catch {
        // Silent background poll retry until user cancels or token expires
      }
    }, 3500);

    return () => window.clearInterval(timer);
  }, [issuedToken, pref?.telegram_connected, queryClient, onConnected]);

  let state: ConnectionState = "not_connected";
  if (pref?.telegram_connected || justConnected) {
    state = "connected";
  } else if (issueTokenMut.isPending) {
    state = "connecting";
  } else if (expired) {
    state = "expired";
  } else if (issuedToken) {
    state = "waiting";
  } else if (feedback?.tone === "err") {
    state = "failed";
  }

  async function copyCommand(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setFeedback({
        tone: "ok",
        text: "Copied /start command to clipboard.",
      });
    } catch {
      setFeedback({
        tone: "err",
        text: "Copy failed. Please copy the command manually.",
      });
    }
  }

  const badge = (() => {
    switch (state) {
      case "connected":
        return (
          <StatusBadge tone="success" withDot>
            Connected
          </StatusBadge>
        );
      case "connecting":
        return <StatusBadge tone="neutral">Connecting</StatusBadge>;
      case "waiting":
        return (
          <StatusBadge tone="warning" withDot>
            Waiting for Telegram Confirmation
          </StatusBadge>
        );
      case "expired":
        return <StatusBadge tone="warning">Link Expired</StatusBadge>;
      case "failed":
        return <StatusBadge tone="danger">Connection Failed</StatusBadge>;
      default:
        return <StatusBadge tone="neutral">Not Connected</StatusBadge>;
    }
  })();

  return (
    <Card
      className={
        welcomeMode ? "border-[#14532D]/25 bg-[#F0FDF4]/50" : undefined
      }
    >
      <CardHeader className={`pb-3 ${welcomeMode ? "pr-10" : ""}`}>
        <div className="flex flex-wrap items-start justify-between gap-2.5">
          <div className="flex min-w-0 items-start gap-3">
            <TelegramMark className="mt-0.5 h-8 w-8 shrink-0" />
            <div className="min-w-0">
              <CardTitle className="text-base font-semibold text-slate-900">
                Connect Your Telegram
              </CardTitle>
              <CardDescription className="mt-0.5 text-xs text-slate-500">
                Send purchase bills on Telegram for automatic AI scanning.
              </CardDescription>
            </div>
          </div>
          <div className="shrink-0">{badge}</div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3.5 text-sm">
        {!welcomeMode && pref?.telegram_onboarding_deferred && !pref?.telegram_connected && (
          <div
            role="note"
            className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            <Clock className="h-3.5 w-3.5 shrink-0 text-amber-700" />
            <span>
              Telegram setup was skipped earlier. Connect anytime to send bills directly from your phone.
            </span>
          </div>
        )}

        {feedback && (
          <div
            role="status"
            className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
              feedback.tone === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-rose-200 bg-rose-50 text-rose-800"
            }`}
          >
            {feedback.tone === "ok" ? (
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            ) : (
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span className="text-slate-500">Official Bot:</span>
            <a
              href={botOpenUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-w-0 items-center gap-1 break-all font-semibold text-[#14532D] hover:underline"
            >
              @{botUsername}
              <ExternalLink className="h-3 w-3 shrink-0" />
            </a>
          </div>
          {state === "connected" && (
            <span className="font-medium text-emerald-700">
              {pref?.telegram_username
                ? `@${pref.telegram_username}`
                : pref?.telegram_chat_masked || "Linked"}
              {pref?.telegram_linked_at
                ? ` · Linked ${formatShortDate(pref.telegram_linked_at)}`
                : ""}
            </span>
          )}
        </div>

        {state === "connected" ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-3.5 py-3 text-xs text-emerald-950">
            <div className="flex items-center gap-2 font-semibold text-[#14532D]">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>Telegram Connected Successfully!</span>
            </div>
            <p className="mt-1 text-slate-600">
              Send any purchase bill photo or PDF to{" "}
              <span className="font-medium text-slate-900">@{botUsername}</span>{" "}
              from your phone. Extracted bills appear automatically in Needs
              Review.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-3">
            <div className="min-w-0 rounded-lg border border-slate-200 bg-white p-3">
              <div className="font-semibold text-[#14532D]">1. Connect</div>
              <p className="mt-1 text-slate-600">Connect Telegram</p>
            </div>
            <div className="min-w-0 rounded-lg border border-slate-200 bg-white p-3">
              <div className="font-semibold text-[#14532D]">2. Open Bot</div>
              <p className="mt-1 break-all text-slate-600">
                Open @{botUsername}
              </p>
            </div>
            <div className="min-w-0 rounded-lg border border-slate-200 bg-white p-3">
              <div className="font-semibold text-[#14532D]">3. Press Start</div>
              <p className="mt-1 text-slate-600">Tap Start in Telegram</p>
            </div>
          </div>
        )}

        {issuedToken && !justConnected && (
          <div className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-medium text-[#14532D]">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Waiting for you to tap Start in @{botUsername}...
              </span>
              {deepLinkUrl && (
                <a
                  href={deepLinkUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-semibold text-[#14532D] underline hover:text-[#114224]"
                >
                  Open @{botUsername}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
            <div className="flex items-center justify-between gap-2 rounded border border-emerald-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900">
              <span className="truncate">{issuedToken.start_command}</span>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => void copyCommand(issuedToken.start_command)}
              >
                <Copy className="h-3.5 w-3.5" />
                Copy
              </Button>
            </div>
            <p className="flex items-center gap-1 text-[11px] text-slate-500">
              <Clock className="h-3 w-3" />
              Expires at{" "}
              {new Date(issuedToken.expires_at).toLocaleTimeString("en-IN")}.
            </p>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          {state !== "connected" ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={issueTokenMut.isPending}
                  onClick={() => issueTokenMut.mutate()}
                >
                  {issueTokenMut.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Link2 className="h-3.5 w-3.5" />
                  )}
                  {state === "expired"
                    ? "Generate New Link"
                    : issuedToken
                      ? "Reopen Telegram Bot"
                      : "Connect Telegram"}
                </Button>

                {issuedToken && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={verifyUpdatesMut.isPending}
                    onClick={() => verifyUpdatesMut.mutate()}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Verify Bot Updates
                  </Button>
                )}
              </div>

              {onDoLater && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-slate-500 hover:text-slate-800"
                  onClick={onDoLater}
                >
                  Do This Later
                </Button>
              )}
            </>
          ) : (
            <>
              <a
                href={botOpenUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#14532D] px-3 text-xs font-medium text-white transition-colors hover:bg-[#114224]"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Open @{botUsername}
              </a>

              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={testMut.isPending}
                onClick={() => testMut.mutate()}
              >
                <Send className="h-3.5 w-3.5" />
                Send Test Notification
              </Button>

              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={issueTokenMut.isPending}
                onClick={() => issueTokenMut.mutate()}
              >
                <Link2 className="h-3.5 w-3.5" />
                Relink Telegram
              </Button>

              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={unlinkMut.isPending}
                onClick={() => unlinkMut.mutate()}
              >
                <Unlink className="h-3.5 w-3.5" />
                Disconnect
              </Button>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
