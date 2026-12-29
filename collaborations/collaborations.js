import { openMinimalProfile } from "../shared/profile-api.js"
;(function () {
    const COLLABORATORS_MANIFEST_PATH = "collaborations/collaborations_manifest.json"

    const closeCollaboratorsSection = document.getElementById("close-collaborators-section")
    const closeCollaboratorsContainer = document.getElementById("close-collaborators")
    const consultantsSection = document.getElementById("consultants-section")
    const consultantsContainer = document.getElementById("consultants")

    if (!closeCollaboratorsContainer && !consultantsContainer) return

    function normaliseCollaboratorEntries(entries, fallbackAffiliation) {
        return Array.isArray(entries)
            ? entries
                  .map((entry) => ({
                      name: String(entry?.name || "").trim(),
                      image: String(entry?.image || "").trim(),
                      affiliation: String(entry?.affiliation || fallbackAffiliation || "").trim(),
                      interests: Array.isArray(entry?.interests) ? entry.interests : [],
                      education: Array.isArray(entry?.education) ? entry.education : [],
                  }))
                  .filter((entry) => entry.name && entry.image)
            : []
    }

    function stripAffiliationMarkup(value) {
        return String(value || "")
            .replace(/<br\s*\/?>/gi, ", ")
            .replace(/<[^>]*>/g, "")
            .replace(/\s+/g, " ")
            .trim()
    }

    function formatAffiliationMarkup(value) {
        return String(value || "")
            .split(/<br\s*\/?>/gi)
            .map((part) => part.trim())
            .filter(Boolean)
            .join("<br>")
    }

    function renderPeopleSection(section, container, entries) {
        if (!container) return

        container.innerHTML = ""

        if (!entries.length) {
            if (section) {
                section.hidden = true
            }
            return
        }

        entries.forEach((entry) => {
            const card = document.createElement("article")
            card.className = "collaboration-person"
            card.tabIndex = 0
            if (entry.affiliation) {
                card.setAttribute("aria-label", entry.name + ", " + stripAffiliationMarkup(entry.affiliation))
            } else {
                card.setAttribute("aria-label", entry.name)
            }

            // Open minimal profile panel on click/Enter (shared with people.js)
            const openMinimal = () => {
                openMinimalProfile({
                    name: entry.name,
                    avatar: entry.image,
                    details: stripAffiliationMarkup(entry.affiliation || ""),
                    interests: entry.interests || [],
                    education: entry.education || [],
                })
            }
            card.addEventListener("click", openMinimal)
            card.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault()
                    openMinimal()
                }
            })
            card.style.cursor = "pointer"

            const photoWrap = document.createElement("div")
            photoWrap.className = "collaboration-person__photo-wrap"

            const photo = document.createElement("img")
            photo.className = "collaboration-person__photo"
            photo.src = entry.image
            photo.alt = entry.name
            photo.loading = "lazy"
            photo.decoding = "async"
            photoWrap.appendChild(photo)

            const body = document.createElement("div")
            body.className = "collaboration-person__body"

            const name = document.createElement("h4")
            name.className = "collaboration-person__name"
            name.textContent = entry.name

            const meta = document.createElement("p")
            meta.className = "collaboration-person__meta"
            meta.innerHTML = formatAffiliationMarkup(entry.affiliation || "Affiliation coming soon")

            body.append(name, meta)
            card.append(photoWrap, body)
            container.appendChild(card)
        })

        if (section) {
            section.hidden = false
        }
    }

    function renderCollaborationsManifest(manifest) {
        renderPeopleSection(
            closeCollaboratorsSection,
            closeCollaboratorsContainer,
            normaliseCollaboratorEntries(manifest?.close_collaborators, "Affiliation coming soon"),
        )
        renderPeopleSection(consultantsSection, consultantsContainer, normaliseCollaboratorEntries(manifest?.consultants, "Consultant"))
    }

    fetch(COLLABORATORS_MANIFEST_PATH)
        .then((response) => {
            if (!response.ok) {
                throw new Error("Could not load close collaborators.")
            }

            return response.json()
        })
        .then((manifest) => {
            renderCollaborationsManifest(manifest)
        })
        .catch(() => {
            if (closeCollaboratorsSection) {
                closeCollaboratorsSection.hidden = true
            }
            if (consultantsSection) {
                consultantsSection.hidden = true
            }
        })
})()
