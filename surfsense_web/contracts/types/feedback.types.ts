import { z } from "zod";

export const feedbackRating = z.enum(["UP", "DOWN"]);
export type FeedbackRating = z.infer<typeof feedbackRating>;

export const feedbackResponse = z.object({
	id: z.number(),
	message_id: z.number(),
	search_space_id: z.number(),
	user_id: z.string().uuid(),
	rating: feedbackRating,
	comment: z.string().nullable(),
	created_at: z.string(),
	updated_at: z.string(),
});
export type FeedbackResponse = z.infer<typeof feedbackResponse>;

export const feedbackListResponse = z.object({
	items: z.array(feedbackResponse),
});
export type FeedbackListResponse = z.infer<typeof feedbackListResponse>;

export const submitFeedbackRequest = z.object({
	message_id: z.number().int().positive(),
	rating: feedbackRating,
	comment: z.string().max(5000).nullable().optional(),
});
export type SubmitFeedbackRequest = z.infer<typeof submitFeedbackRequest>;
