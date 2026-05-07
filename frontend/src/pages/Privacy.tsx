import { Link } from 'react-router-dom';

export const Privacy = () => {
  return (
    <div className="min-h-screen bg-surface text-on-surface">
      {/* Nav */}
      <header className="border-b border-outline-variant px-5 sm:px-8 py-4 flex items-center justify-between max-w-4xl mx-auto">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="w-6 h-6 rounded-lg bg-violet-600 flex items-center justify-center">
            <span
              className="material-symbols-outlined text-white"
              style={{ fontVariationSettings: "'FILL' 1", fontSize: '13px' }}
            >
              lightbulb
            </span>
          </div>
          <span className="text-sm font-semibold text-on-surface">StudyForesight</span>
        </Link>
        <Link
          to="/"
          className="text-sm text-on-surface-variant hover:text-on-surface transition-colors"
        >
          ← Back
        </Link>
      </header>

      {/* Content */}
      <main className="max-w-4xl mx-auto px-5 sm:px-8 py-12">
        <h1 className="text-3xl font-bold text-on-surface mb-2">Privacy Policy</h1>
        <p className="text-sm text-on-surface-variant mb-10">Last updated: March 29, 2026</p>

        <div className="prose prose-sm max-w-none space-y-8 text-on-surface-variant leading-relaxed">
          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">1. What We Collect</h2>
            <p>When you use StudyForesight, we collect:</p>
            <ul className="list-disc pl-5 mt-2 space-y-1">
              <li>
                <strong className="text-on-surface">Account information</strong> — your email
                address and profile data via Clerk authentication.
              </li>
              <li>
                <strong className="text-on-surface">Uploaded documents</strong> — files you upload
                (PDF, DOCX, TXT, images, audio) are stored in a private Supabase Storage bucket
                accessible only to your account.
              </li>
              <li>
                <strong className="text-on-surface">Usage data</strong> — anonymised analytics
                (pages visited, feature usage) via PostHog to help us improve the product.
              </li>
              <li>
                <strong className="text-on-surface">Error reports</strong> — crash and error data
                via Sentry, which may include stack traces but never document content.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">
              2. Google Drive Integration
            </h2>
            <p>
              If you choose to connect your Google Drive account, StudyForesight requests the
              following OAuth scopes:
            </p>
            <ul className="list-disc pl-5 mt-2 space-y-1">
              <li>
                <code className="bg-surface-container px-1 rounded text-xs">drive.readonly</code> —
                read files you explicitly select for import.
              </li>
              <li>
                <code className="bg-surface-container px-1 rounded text-xs">
                  drive.metadata.readonly
                </code>{' '}
                — list and display your Drive files so you can choose what to import.
              </li>
            </ul>
            <p className="mt-3">
              We request only read-only access.{' '}
              <strong className="text-on-surface">
                We never create, modify, or delete any files in your Google Drive.
              </strong>
            </p>
            <p className="mt-3">
              When you import a file from Drive, a copy of that file is downloaded and stored in
              your private StudyForesight storage bucket — the same way a directly uploaded file is
              stored. The connection to your Drive is not used for any purpose other than letting
              you browse and import files.
            </p>
            <p className="mt-3">
              Your Google OAuth access token and refresh token are encrypted at rest using AES-256
              (Fernet) before being stored in our database. You can disconnect your Google Drive
              account at any time from{' '}
              <strong className="text-on-surface">Settings → Integrations</strong>, which
              permanently deletes the stored tokens.
            </p>
            <p className="mt-3">
              StudyForesight's use and transfer of information received from Google APIs adheres to
              the{' '}
              <a
                href="https://developers.google.com/terms/api-services-user-data-policy"
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary hover:underline"
              >
                Google API Services User Data Policy
              </a>
              , including the Limited Use requirements.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">3. How We Use Your Data</h2>
            <ul className="list-disc pl-5 space-y-1">
              <li>
                To extract text and generate embeddings from your documents for the AI study
                features.
              </li>
              <li>To generate flashcards and provide AI-powered chat about your documents.</li>
              <li>To track your spaced-repetition review schedule.</li>
              <li>
                We <strong className="text-on-surface">do not</strong> sell, rent, or share your
                documents or personal data with third parties for advertising or marketing.
              </li>
              <li>
                Document content is sent to Cloudflare Workers AI solely to generate embeddings and
                AI responses. Cloudflare's data processing terms apply.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">4. Data Retention</h2>
            <p>
              Documents you delete are soft-deleted immediately (no longer visible or accessible)
              and permanently purged from storage within 30 days. When you delete your account, all
              your data — documents, flashcards, chat history, and OAuth tokens — is permanently
              deleted within 30 days.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">5. Third-Party Services</h2>
            <p>
              StudyForesight uses the following third-party services, each subject to their own
              privacy policy:
            </p>
            <ul className="list-disc pl-5 mt-2 space-y-1">
              <li>
                <strong className="text-on-surface">Clerk</strong> — authentication and user
                management.
              </li>
              <li>
                <strong className="text-on-surface">Supabase</strong> — database and file storage
                (hosted on AWS).
              </li>
              <li>
                <strong className="text-on-surface">Pinecone</strong> — vector embeddings storage
                for semantic search.
              </li>
              <li>
                <strong className="text-on-surface">Cloudflare Workers AI</strong> — LLM inference
                and embeddings generation.
              </li>
              <li>
                <strong className="text-on-surface">Upstash</strong> — Redis cache and message
                queue.
              </li>
              <li>
                <strong className="text-on-surface">Stripe</strong> — payment processing (we never
                store card details).
              </li>
              <li>
                <strong className="text-on-surface">Resend</strong> — transactional email delivery.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">6. Your Rights</h2>
            <p>
              You may request access to, correction of, or deletion of your personal data at any
              time by contacting us or deleting your account from the Account page. We will respond
              within 30 days.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">
              7. Changes to This Policy
            </h2>
            <p>
              We may update this policy occasionally. We will notify you of material changes via
              email or an in-app notice. Continued use of the service after changes constitutes
              acceptance.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">8. Contact</h2>
            <p>
              Questions about this policy? Contact us through the in-app support form on the
              Settings page.
            </p>
          </section>
        </div>
      </main>

      <footer className="border-t border-outline-variant mt-16 py-8 text-center text-xs text-on-surface-variant">
        <div className="flex items-center justify-center gap-4">
          <Link to="/privacy" className="hover:text-on-surface transition-colors">
            Privacy Policy
          </Link>
          <span>·</span>
          <Link to="/terms" className="hover:text-on-surface transition-colors">
            Terms of Service
          </Link>
          <span>·</span>
          <span>&copy; {new Date().getFullYear()} StudyForesight</span>
        </div>
      </footer>
    </div>
  );
};
