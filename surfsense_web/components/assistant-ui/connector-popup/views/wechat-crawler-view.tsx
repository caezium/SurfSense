"use client";

import { TagInput, type Tag as TagType } from "emblor";
import { useAtom } from "jotai";
import { ArrowLeft, Info } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FC, useCallback, useState } from "react";
import { toast } from "sonner";
import { createDocumentMutationAtom } from "@/atoms/documents/document-mutation.atoms";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { EnumConnectorName } from "@/contracts/enums/connector";
import { getConnectorIcon } from "@/contracts/enums/connectorIcons";

const WECHAT_ARTICLE_URL_RE = /https?:\/\/mp\.weixin\.qq\.com\/s\/[\w\-=]+(?:[?&][^\s]*)?/;
const WECHAT_ANY_URL_RE = /https?:\/\/mp\.weixin\.qq\.com\/s\/[\w\-=]+(?:[?&][^\s]*)?/gi;

function isWeChatArticleUrl(url: string): boolean {
	return WECHAT_ARTICLE_URL_RE.test(url.trim());
}

function extractWeChatUrls(text: string): string[] {
	const matches = text.match(WECHAT_ANY_URL_RE);
	return matches ? [...new Set(matches)] : [];
}

interface WeChatCrawlerViewProps {
	searchSpaceId: string;
	onBack: () => void;
}

export const WeChatCrawlerView: FC<WeChatCrawlerViewProps> = ({ searchSpaceId, onBack }) => {
	const t = useTranslations("add_wechat");
	const [urlTags, setUrlTags] = useState<TagType[]>([]);
	const [activeTagIndex, setActiveTagIndex] = useState<number | null>(null);
	const [error, setError] = useState<string | null>(null);

	const [createDocumentMutation] = useAtom(createDocumentMutationAtom);
	const { mutate: createWeChatDocument, isPending: isSubmitting } = createDocumentMutation;

	const handlePaste = useCallback(
		(e: React.ClipboardEvent<HTMLDivElement>) => {
			const text = e.clipboardData.getData("text/plain");
			if (!text) return;

			const urls = extractWeChatUrls(text);
			if (urls.length === 0) return;

			e.preventDefault();

			setUrlTags((prev) => {
				const existingTexts = new Set(prev.map((tag) => tag.text));
				const newTags = urls
					.filter((url) => !existingTexts.has(url.trim()))
					.map((url) => ({
						id: `${Date.now()}-${Math.random()}`,
						text: url.trim(),
					}));
				if (newTags.length === 0) {
					toast(t("duplicate_url_toast"), {
						description: t("duplicate_url_toast_desc"),
					});
				}
				return newTags.length > 0 ? [...prev, ...newTags] : prev;
			});
		},
		[t]
	);

	const handleAddTag = (text: string) => {
		if (!isWeChatArticleUrl(text)) {
			toast(t("invalid_url_toast"), {
				description: t("invalid_url_toast_desc"),
			});
			return;
		}

		if (urlTags.some((tag) => tag.text === text)) {
			toast(t("duplicate_url_toast"), {
				description: t("duplicate_url_toast_desc"),
			});
			return;
		}

		setUrlTags([...urlTags, { id: Date.now().toString(), text }]);
	};

	const handleSubmit = () => {
		if (urlTags.length === 0) {
			setError(t("error_no_url"));
			return;
		}

		const invalidUrls = urlTags.filter((tag) => !isWeChatArticleUrl(tag.text));
		if (invalidUrls.length > 0) {
			setError(t("error_invalid_urls", { urls: invalidUrls.map((tag) => tag.text).join(", ") }));
			return;
		}

		setError(null);

		toast(t("processing_toast"), {
			description: t("processing_toast_desc"),
		});

		const urls = urlTags.map((tag) => tag.text);

		createWeChatDocument(
			{
				document_type: "WECHAT_ARTICLE",
				content: urls,
				search_space_id: parseInt(searchSpaceId, 10),
			},
			{
				onSuccess: () => {
					toast(t("success_toast"), {
						description: t("success_toast_desc"),
					});
					onBack();
				},
				onError: (error: unknown) => {
					const errorMessage = error instanceof Error ? error.message : t("error_generic");
					setError(errorMessage);
					toast(t("error_toast"), {
						description: `${t("error_toast_desc")}: ${errorMessage}`,
					});
				},
			}
		);
	};

	return (
		<div className="flex-1 flex flex-col min-h-0 overflow-hidden">
			<div className="shrink-0 px-6 sm:px-12 pt-8 sm:pt-10">
				<button
					type="button"
					onClick={onBack}
					className="flex items-center gap-2 text-xs sm:text-sm text-muted-foreground hover:text-foreground mb-6 w-fit"
				>
					<ArrowLeft className="size-4" />
					Back to connectors
				</button>

				<div className="flex items-center gap-4 mb-6">
					<div className="flex h-14 w-14 items-center justify-center rounded-xl border border-slate-400/30">
						{getConnectorIcon(EnumConnectorName.WECHAT_CONNECTOR, "h-7 w-7")}
					</div>
					<div>
						<h2 className="text-xl sm:text-2xl font-semibold tracking-tight">{t("title")}</h2>
						<p className="text-xs sm:text-base text-muted-foreground mt-1">{t("subtitle")}</p>
					</div>
				</div>
			</div>

			<div className="flex-1 min-h-0 overflow-y-auto px-6 sm:px-12">
				<div className="space-y-4 pb-6">
					<div className="space-y-2">
						<Label htmlFor="wechat-url-input" className="text-sm sm:text-base">
							{t("label")}
						</Label>
						<div onPasteCapture={handlePaste}>
							<TagInput
								id="wechat-url-input"
								tags={urlTags}
								setTags={setUrlTags}
								placeholder={t("placeholder")}
								onAddTag={handleAddTag}
								styleClasses={{
									inlineTagsContainer:
										"border border-slate-400/20 rounded-lg bg-muted/50 shadow-sm shadow-black/5 transition-shadow focus-within:border-slate-400/40 focus-within:outline-none focus-within:ring-[3px] focus-within:ring-ring/20 p-1 gap-1",
									input:
										"w-full min-w-[80px] focus-visible:outline-none shadow-none px-2 h-7 text-foreground/90 placeholder:text-muted-foreground bg-transparent",
									tag: {
										body: "h-7 relative bg-background border border-input hover:bg-background rounded-md font-medium text-xs ps-2 pe-7 flex",
										closeButton:
											"absolute -inset-y-px -end-px p-0 rounded-e-lg flex size-7 transition-colors outline-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring/70 text-muted-foreground/80 hover:text-foreground",
									},
								}}
								activeTagIndex={activeTagIndex}
								setActiveTagIndex={setActiveTagIndex}
							/>
						</div>
						<p className="text-xs text-muted-foreground mt-1">{t("hint")}</p>
					</div>

					{error && <div className="text-sm text-red-500 mt-2">{error}</div>}

					<div className="flex items-start gap-3 rounded-lg border border-blue-200/50 bg-blue-50/50 dark:border-blue-500/20 dark:bg-blue-950/20 p-4 text-sm">
						<Info className="size-4 mt-0.5 shrink-0 text-blue-600 dark:text-blue-400" />
						<p className="text-muted-foreground">{t("login_wall_tip")}</p>
					</div>

					<div className="bg-muted/50 rounded-lg p-4 text-sm">
						<h4 className="font-medium mb-2">{t("tips_title")}</h4>
						<ul className="list-disc pl-5 space-y-1 text-muted-foreground">
							<li>{t("tip_1")}</li>
							<li>{t("tip_2")}</li>
							<li>{t("tip_3")}</li>
							<li>{t("tip_4")}</li>
						</ul>
					</div>
				</div>
			</div>

			<div className="shrink-0 flex items-center justify-between px-6 sm:px-12 py-6 bg-muted border-t border-border">
				<Button
					variant="ghost"
					onClick={onBack}
					disabled={isSubmitting}
					className="text-xs sm:text-sm"
				>
					{t("cancel")}
				</Button>
				<Button
					onClick={handleSubmit}
					disabled={isSubmitting || urlTags.length === 0}
					className="relative text-xs sm:text-sm min-w-[140px] disabled:opacity-50 disabled:cursor-not-allowed disabled:pointer-events-none"
				>
					<span className={isSubmitting ? "opacity-0" : ""}>{t("submit")}</span>
					{isSubmitting && <Spinner size="sm" className="absolute" />}
				</Button>
			</div>
		</div>
	);
};
