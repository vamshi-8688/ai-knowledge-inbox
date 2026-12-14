
import { NextResponse } from "next/server";

type Context = {
  params: Promise<{ message_id: string }>;
};

export async function POST(request: Request, context: Context) {
  try {
    const { message_id } = await context.params;
    const body = await request.json();

    const baseUrl = process.env.API_BASE_URL;
    const apiKey = process.env.API_KEY;

    if (!baseUrl || !apiKey) {
      return NextResponse.json(
        { detail: "Backend configuration is missing." },
        { status: 500 }
      );
    }

    const response = await fetch(
      `${baseUrl}/approvals/${encodeURIComponent(message_id)}/review`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": apiKey,
        },
        body: JSON.stringify(body),
        cache: "no-store",
      }
    );

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch {
    return NextResponse.json(
      { detail: "Could not submit the approval decision." },
      { status: 502 }
    );
  }
}
