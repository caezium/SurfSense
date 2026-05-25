"use client";

import { useMutation } from "@tanstack/react-query";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FC, useState } from "react";
import { toast } from "sonner";
import { TooltipIconButton } from "@/components/assistant-ui/tooltip-icon-button";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import type { FeedbackRating, SubmitFeedbackRequest } from "@/contracts/types/feedback.types";
import { feedbackApiService } from "@/lib/apis/feedback-api.service";
import { AppError } from "@/lib/error";
import { cn } from "@/lib/utils";

interface FeedbackWidgetProps {
	dbMessageId: number;
}

export const FeedbackWidget: FC<FeedbackWidgetProps> = ({ dbMessageId }) => {
	const t = useTranslations("feedback");

	// Optimistic local state: the current user's reaction. Cleared if the POST
	// fails so the UI reflects the truth on the server.
	const [optimisticRating, setOptimisticRating] = useState<FeedbackRating | null>(null);
	const [commentOpen, setCommentOpen] = useState(false);
	const [commentDraft, setCommentDraft] = useState("");
	const [submittedComment, setSubmittedComment] = useState<string | null>(null);

	const mutation = useMutation({
		mutationFn: (req: SubmitFeedbackRequest) => feedbackApiService.submitFeedback(req),
		onError: (error) => {
			// Per-call onError handlers in handleRate / handleSubmitComment own the
			// optimistic-state rollback. This is just for surfacing the failure.
			if (error instanceof AppError && error.message) {
				toast.error(error.message);
				return;
			}
			toast.error(t("error_toast"));
		},
	});

	const handleRate = (rating: FeedbackRating) => {
		const previousRating = optimisticRating;
		const previousComment = submittedComment;
		// Optimistic update — paint the active button immediately.
		setOptimisticRating(rating);
		mutation.mutate(
			{
				message_id: dbMessageId,
				rating,
				comment: submittedComment,
			},
			{
				onError: () => {
					setOptimisticRating(previousRating);
					setSubmittedComment(previousComment);
				},
			}
		);
	};

	const handleSubmitComment = () => {
		// Comment can only be submitted alongside a rating — default to UP if
		// the user hasn't reacted yet but is leaving freeform feedback.
		const ratingToSend = optimisticRating ?? "UP";
		const previousRating = optimisticRating;
		const previousComment = submittedComment;
		const trimmed = commentDraft.trim();
		const commentToSend = trimmed.length === 0 ? null : trimmed;

		setOptimisticRating(ratingToSend);
		setSubmittedComment(commentToSend);
		setCommentOpen(false);

		mutation.mutate(
			{
				message_id: dbMessageId,
				rating: ratingToSend,
				comment: commentToSend,
			},
			{
				onError: () => {
					setOptimisticRating(previousRating);
					setSubmittedComment(previousComment);
				},
				onSuccess: () => {
					toast.success(t("comment_saved_toast"));
				},
			}
		);
	};

	const isUp = optimisticRating === "UP";
	const isDown = optimisticRating === "DOWN";
	const hasComment = !!submittedComment;

	return (
		<>
			<TooltipIconButton
				tooltip={isUp ? t("undo") : t("helpful")}
				onClick={() => handleRate("UP")}
				className={cn(isUp && "text-primary")}
				aria-pressed={isUp}
			>
				<ThumbsUp className={cn("size-4", isUp && "fill-current")} />
			</TooltipIconButton>
			<TooltipIconButton
				tooltip={isDown ? t("undo") : t("not_helpful")}
				onClick={() => handleRate("DOWN")}
				className={cn(isDown && "text-destructive")}
				aria-pressed={isDown}
			>
				<ThumbsDown className={cn("size-4", isDown && "fill-current")} />
			</TooltipIconButton>
			<Popover
				open={commentOpen}
				onOpenChange={(open) => {
					setCommentOpen(open);
					if (open) {
						setCommentDraft(submittedComment ?? "");
					}
				}}
			>
				<PopoverTrigger asChild>
					<button
						type="button"
						className={cn(
							"ml-1 rounded-md px-2 py-1 text-xs transition-colors",
							hasComment
								? "text-primary hover:bg-primary/10"
								: "text-muted-foreground hover:bg-muted hover:text-foreground"
						)}
					>
						{hasComment ? t("edit_comment") : t("add_comment")}
					</button>
				</PopoverTrigger>
				<PopoverContent align="start" className="w-80 space-y-2">
					<p className="text-sm font-medium">{t("comment_label")}</p>
					<Textarea
						value={commentDraft}
						onChange={(e) => setCommentDraft(e.target.value)}
						placeholder={t("comment_placeholder")}
						rows={4}
						maxLength={5000}
					/>
					<div className="flex justify-end gap-2">
						<Button
							variant="ghost"
							size="sm"
							onClick={() => setCommentOpen(false)}
							disabled={mutation.isPending}
						>
							{t("cancel")}
						</Button>
						<Button size="sm" onClick={handleSubmitComment} disabled={mutation.isPending}>
							{t("submit")}
						</Button>
					</div>
				</PopoverContent>
			</Popover>
		</>
	);
};
