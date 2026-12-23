import { Empty } from "@/components/ui";

/** Browser PDF viewer; phones without one get a button instead of a blank frame. */
export function PdfFrame({ url, title, page }: { url: string; title: string; page?: number | null }) {
  if (navigator.pdfViewerEnabled === false) {
    return (
      <Empty
        title="This browser can't show PDFs inside a page"
        action={
          <a className="btn btn-primary" href={url} target="_blank" rel="noopener">
            Open the PDF
          </a>
        }
      />
    );
  }
  // Viewers read the page only when they load, so another page needs a new frame.
  return <iframe key={page} className="pdf-frame" src={`${url}#${page ? `page=${page}&` : ""}navpanes=0&view=FitH`} title={title} />;
}
