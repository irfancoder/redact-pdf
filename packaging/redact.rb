# redact from irfancoder/redact-pdf: truly redact text across many PDFs.
# Draft of the formula in irfancoder/homebrew-tools (Formula/redact.rb), which sets the sha256.
# To release: tag redact-pdf, then update url and sha256 in the tap's formula.
class Redact < Formula
  include Language::Python::Virtualenv

  desc "Truly redact text across many PDFs"
  homepage "https://github.com/irfancoder/redact-pdf"
  url "https://github.com/irfancoder/redact-pdf/archive/refs/tags/v0.1.0.tar.gz"
  # sha256: set in the tap once v0.1.0 is tagged
  license "AGPL-3.0-or-later"

  depends_on "python@3.15"

  # PyMuPDF as PyPI's wheel (it bundles MuPDF), kept at 1.27.x like pyproject's <1.28 pin.
  resource "pymupdf" do
    on_arm do
      url "https://files.pythonhosted.org/packages/01/89/3f8edd6c4f50ca370e2a2f2a3011face36f3760728ffe76dffec91c0fca0/pymupdf-1.27.2.3-cp310-abi3-macosx_11_0_arm64.whl",
          using: :nounzip
      sha256 "660d93cb6da5bbddf11d3982ae27745dd3a9902d9f24cdb69adab83962294b5a"
    end
    on_intel do
      url "https://files.pythonhosted.org/packages/dc/09/ddbdfa7ee91fbabd6f63d7d744884cbdfe3e7ff9b8604749fb38bddf5c5d/pymupdf-1.27.2.3-cp310-abi3-macosx_10_9_x86_64.whl",
          using: :nounzip
      sha256 "fc1bc3cae6e9e150b0dbb0a9221bdfd411d65f0db2fe359eaa22467d7cc2a05f"
    end
  end

  # redact's build backend, as a wheel so the install needs no Rust and no network.
  resource "uv-build" do
    on_arm do
      url "https://files.pythonhosted.org/packages/6a/88/15561f32e05d36720fd7e63d71ca74913de0bb80a3b444318a00620e3d26/uv_build-0.9.30-py3-none-macosx_11_0_arm64.whl",
          using: :nounzip
      sha256 "f1c7e3115c51a652bea99ade840550cf2a926ab168ef113a56a8349acaec7db4"
    end
    on_intel do
      url "https://files.pythonhosted.org/packages/47/7c/9e89569f660366332512e8b84645a961a70cead48b07fe07bd4b3a6f8fc7/uv_build-0.9.30-py3-none-macosx_10_12_x86_64.whl",
          using: :nounzip
      sha256 "a4659fc84ad5810a76127c22eabbd19e17b48449e784a392999a12aa052e6c17"
    end
  end

  def install
    venv = virtualenv_create(libexec, "python3.15")
    %w[uv-build pymupdf].each do |name|
      r = resource(name)
      r.stage { venv.pip_install Pathname.pwd/r.downloader.basename }
    end
    # uv_build finds its uv-build executable on PATH.
    ENV.prepend_path "PATH", libexec/"bin"
    venv.pip_install_and_link buildpath, build_isolation: false
    # Link only redact.
    bin.children.each { |f| f.unlink unless f.basename.to_s == "redact" }
  end

  test do
    (testpath/"patterns.txt").write "John Smith\n"
    python = libexec/"bin/python"
    system python, "-c", <<~PYTHON
      import pymupdf
      doc = pymupdf.open()
      doc.new_page().insert_text((72, 72), "Hi John Smith")
      doc.save("in.pdf")
    PYTHON

    system bin/"redact", "-p", "patterns.txt", "-o", "out", "in.pdf"

    text = shell_output("#{python} -c 'import pymupdf; print(pymupdf.open(\"out/in.pdf\")[0].get_text())'")
    assert_match "[REDACTED]", text
    refute_match "Smith", text

    assert_equal "redact #{version}\n", shell_output("#{bin}/redact --version")
  end
end
