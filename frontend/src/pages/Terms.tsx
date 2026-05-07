import { Link } from 'react-router-dom';

export const Terms = () => {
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
        <h1 className="text-3xl font-bold text-on-surface mb-2">Terms of Service</h1>
        <p className="text-sm text-on-surface-variant mb-10">Last updated: March 29, 2026</p>

        <div className="prose prose-sm max-w-none space-y-8 text-on-surface-variant leading-relaxed">
          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">1. Acceptance of Terms</h2>
            <p>
              By creating an account or using StudyForesight ("the Service"), you agree to these
              Terms of Service. If you do not agree, do not use the Service.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">2. Use of the Service</h2>
            <p>You agree to use the Service only for lawful purposes. You must not:</p>
            <ul className="list-disc pl-5 mt-2 space-y-1">
              <li>Upload content you do not have the right to use.</li>
              <li>Attempt to reverse-engineer, scrape, or abuse the API.</li>
              <li>Use the Service to infringe the intellectual property rights of others.</li>
              <li>
                Upload malicious files or content designed to harm the Service or other users.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">3. Your Content</h2>
            <p>
              You retain full ownership of the documents and data you upload. By uploading content,
              you grant StudyForesight a limited, non-exclusive licence to process and store that
              content solely to provide the Service to you. We do not claim ownership of your
              content and do not use it to train AI models.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">
              4. Google Drive Integration
            </h2>
            <p>
              The Google Drive integration allows you to import files from your personal Google
              Drive into your StudyForesight library. By connecting your Google Drive account you
              authorise StudyForesight to:
            </p>
            <ul className="list-disc pl-5 mt-2 space-y-1">
              <li>Read and list files in your Google Drive on your behalf.</li>
              <li>Download files you explicitly select for import.</li>
            </ul>
            <p className="mt-3">
              StudyForesight will <strong className="text-on-surface">never</strong> create, modify,
              delete, or share your Google Drive files. You can revoke this access at any time from
              Settings or directly via your Google Account permissions page.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">5. Storage and Quotas</h2>
            <p>
              Free accounts are subject to storage and usage limits as displayed in the application.
              We reserve the right to modify these limits with reasonable notice. Exceeding your
              quota may prevent new uploads until you free up space or upgrade your plan.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">
              6. Availability and Limitations
            </h2>
            <p>
              We aim for high availability but do not guarantee uninterrupted access. The Service is
              provided "as is" without warranties of any kind, express or implied. StudyForesight is
              not liable for any loss of data or damages arising from use of the Service.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">7. Account Termination</h2>
            <p>
              You may delete your account at any time from the Account page. We may suspend or
              terminate accounts that violate these terms. Upon termination, your data is
              soft-deleted immediately and permanently purged within 30 days.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">
              8. Changes to These Terms
            </h2>
            <p>
              We may update these terms from time to time. Continued use of the Service after
              changes constitutes acceptance of the updated terms. We will notify you of material
              changes via email.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">9. Governing Law</h2>
            <p>
              These terms are governed by applicable law. Any disputes shall be resolved through
              good-faith negotiation before pursuing formal legal proceedings.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-on-surface mb-3">10. Contact</h2>
            <p>
              Questions about these terms? Contact us through the in-app support form on the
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
