
import { NextResponse } from "next/server";

export async function GET(
  request: Request,
  { params }: { params: Promise<{ message_id: string }> }
) {
  try {
    const { message_id } = await params;
    const baseUrl = process.env.API_BASE_URL;
    const apiKey = process.env.API_KEY;

    if (!baseUrl || !apiKey) {
      return NextResponse.json(
        { detail: "Backend configuration is missing." },
        { status: 500 }
      );
    }

    const response = await fetch(
      `${baseUrl}/approvals/${encodeURIComponent(message_id)}`,
      {
        method: "GET",
        headers: { "X-API-Key": apiKey },
        cache: "no-store",
      }
    );

    const data = await response.json();

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error("Approval GET error:", error);

    return NextResponse.json(
      { detail: "Could not connect to approval service." },
      { status: 502 }
    );
  }
}
