/**
 * Supabase Edge Function: process-document
 *
 * Receives QStash webhook callbacks, verifies the signature, and forwards
 * the processing job to the FastAPI backend's internal endpoint.
 */

import { Receiver } from "@upstash/qstash";

const QSTASH_CURRENT_SIGNING_KEY = Deno.env.get("QSTASH_CURRENT_SIGNING_KEY") ?? "";
const QSTASH_NEXT_SIGNING_KEY = Deno.env.get("QSTASH_NEXT_SIGNING_KEY") ?? "";

// Internal FastAPI backend URL (same Render/Railway deployment)
const BACKEND_INTERNAL_URL =
  Deno.env.get("BACKEND_INTERNAL_URL") ?? "http://localhost:8000";

const receiver = new Receiver({
  currentSigningKey: QSTASH_CURRENT_SIGNING_KEY,
  nextSigningKey: QSTASH_NEXT_SIGNING_KEY,
});

Deno.serve(async (req: Request): Promise<Response> => {
  if (req.method !== "POST") {
    return new Response("Method Not Allowed", { status: 405 });
  }

  // Read raw body for signature verification
  const rawBody = await req.text();

  // Verify QStash signature
  try {
    const isValid = await receiver.verify({
      signature: req.headers.get("upstash-signature") ?? "",
      body: rawBody,
    });

    if (!isValid) {
      console.error("QStash signature verification failed");
      return new Response("Unauthorized", { status: 401 });
    }
  } catch (err) {
    console.error("QStash signature verification error:", err);
    return new Response("Unauthorized", { status: 401 });
  }

  // Parse message body
  let message: {
    document_id: string;
    user_id: string;
    storage_path: string;
    file_type: string;
    processing_id: string;
  };

  try {
    message = JSON.parse(rawBody);
  } catch (err) {
    console.error("Failed to parse message body:", err);
    return new Response("Bad Request: invalid JSON", { status: 400 });
  }

  const { document_id, user_id, storage_path, file_type, processing_id } = message;

  if (!document_id || !user_id || !storage_path || !file_type || !processing_id) {
    return new Response("Bad Request: missing required fields", { status: 400 });
  }

  // Forward to FastAPI internal processing endpoint
  try {
    const internalSecret = Deno.env.get("INTERNAL_SECRET") ?? "";
    const backendResponse = await fetch(
      `${BACKEND_INTERNAL_URL}/internal/process-document`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Internal-Secret": internalSecret,
        },
        body: JSON.stringify({ document_id, user_id, storage_path, file_type, processing_id }),
      }
    );

    if (!backendResponse.ok) {
      const errorText = await backendResponse.text();
      console.error(
        `Backend processing failed: status=${backendResponse.status} body=${errorText}`
      );
      return new Response("Internal Server Error: processing failed", { status: 500 });
    }

    const result = await backendResponse.json();
    console.log("Document processing completed:", result);
    return new Response(JSON.stringify(result), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    console.error("Failed to call backend processing endpoint:", err);
    return new Response("Internal Server Error", { status: 500 });
  }
});
