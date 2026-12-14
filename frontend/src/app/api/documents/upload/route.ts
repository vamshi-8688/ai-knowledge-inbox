
import { NextRequest, NextResponse } from "next/server";

export async function POST(request: NextRequest) {
  try {
    const incoming = await request.formData();
    const file = incoming.get("file");

    if (!(file instanceof File)) {
      return NextResponse.json(
        { detail: "Please select a PDF or TXT file." },
        { status: 400 }
      );
    }

    const outgoing = new FormData();
    outgoing.append("file", file);

    const response = await fetch(
      `${process.env.API_BASE_URL}/documents/upload`,
      {
        method: "POST",
        headers: {
          "X-API-Key": process.env.API_KEY ?? "",
        },
        body: outgoing,
        cache: "no-store",
      }
    );

    const data = await response.json();

    return NextResponse.json(data, {
      status: response.status,
    });
  } catch {
    return NextResponse.json(
      { detail: "Unable to upload the document to the backend." },
      { status: 502 }
    );
  }
}
