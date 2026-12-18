import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { notificationsApi } from "@/lib/api";
import type { NotificationPreference } from "@/types/notifications";
import { TelegramOnboardingCard } from "@/components/telegram/TelegramOnboardingCard";
import { Button } from "@/components/ui/button";

interface FirstLoginTelegramModalProps {
  open: boolean;
  pref?: NotificationPreference;
  onDismissed: () => void;
}

export function FirstLoginTelegramModal({
  open,
  pref,
  onDismissed,
}: FirstLoginTelegramModalProps) {
  const queryClient = useQueryClient();
  const [connectedDone, setConnectedDone] = useState(false);

  const neverAskMut = useMutation({
    mutationFn: notificationsApi.deferTelegramOnboarding,
    onSuccess: (updated) => {
      queryClient.setQueryData(["notification-preferences"], updated);
      onDismissed();
    },
    onError: () => {
      onDismissed();
    },
  });

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Connect Your Telegram"
    >
      <div className="relative w-full max-w-xl rounded-xl bg-white shadow-2xl">
        <button
          type="button"
          aria-label="Close Telegram onboarding"
          onClick={onDismissed}
          className="absolute right-3 top-3 z-10 rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
        >
          <X className="h-4 w-4" />
        </button>

        <TelegramOnboardingCard
          pref={pref}
          welcomeMode
          onDoLater={connectedDone ? undefined : onDismissed}
          onConnected={() => setConnectedDone(true)}
        />

        {!connectedDone && !pref?.telegram_connected && (
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-2.5 text-[11px] text-slate-500">
            <span>Prefer uploading bills directly on the web?</span>
            <button
              type="button"
              disabled={neverAskMut.isPending}
              onClick={() => neverAskMut.mutate()}
              className="font-medium text-slate-600 underline hover:text-slate-900 disabled:opacity-50"
            >
              Don&apos;t ask again
            </button>
          </div>
        )}

        {(connectedDone || pref?.telegram_connected) && (
          <div className="flex justify-end border-t border-slate-100 px-5 py-3">
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={onDismissed}
            >
              Continue to Dashboard
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
