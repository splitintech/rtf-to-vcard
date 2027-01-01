import Contacts
import Foundation

struct Expected: Decodable {
    let name, organization, title, note: String
    let emails, phones: [String]
}

enum CheckError: Error { case mismatch(String) }

func require(_ condition: Bool, _ context: String) throws {
    if !condition { throw CheckError.mismatch(context) }
}

func checkFields(_ contacts: [CNContact], _ expected: [Expected], stage: String) throws {
    try require(contacts.count == expected.count, stage + " contact count")
    for (person, fixture) in zip(contacts, expected) {
        let id = stage + " " + fixture.name + " "
        try require(person.givenName == fixture.name && person.familyName.isEmpty, id + "name")
        try require(person.organizationName == fixture.organization && person.jobTitle == fixture.title, id + "organization/title")
        try require(person.emailAddresses.map { $0.value as String } == fixture.emails, id + "emails")
        try require(person.phoneNumbers.map { $0.value.stringValue } == fixture.phones, id + "phones")
    }
}

func checkFile(_ url: URL, manifest: URL) throws {
    let expected = try JSONDecoder().decode([Expected].self, from: Data(contentsOf: manifest))
    let input = try Data(contentsOf: url)
    let imported = try CNContactVCardSerialization.contacts(with: input)
    try checkFields(imported, expected, stage: "import")
    for (person, fixture) in zip(imported, expected) {
        try require(person.isKeyAvailable(CNContactNoteKey) && person.note == fixture.note, "imported note " + fixture.name)
    }

    let exported = try CNContactVCardSerialization.data(with: imported)
    let reopened = try CNContactVCardSerialization.contacts(with: exported)
    try checkFields(reopened, expected, stage: "re-export")
    let retainedNotes = zip(reopened, expected).filter { person, fixture in
        person.isKeyAvailable(CNContactNoteKey) && person.note == fixture.note
    }.count
    let categories = String(decoding: exported, as: UTF8.self).components(separatedBy: .newlines)
        .filter { $0.uppercased().hasPrefix("CATEGORIES:") }.count
    // Parsing a repeated file exercises duplicate records without opening an address book.
    let duplicates = try CNContactVCardSerialization.contacts(with: input + input)
    try checkFields(duplicates, expected + expected, stage: "repeated input")
    print("Apple Contacts framework: \(imported.count) contacts imported, re-exported and reopened. Repeated input contained \(duplicates.count) records.")
    print("Native re-export retained \(retainedNotes)/\(expected.count) notes and \(categories) category properties.")
}


// This option is for an explicitly designated, empty local account. The ordinary
// compatibility check above does all of its work in memory.
func checkEmptyStore(_ input: URL, manifest: URL, hosted: Bool) throws {
    let environment = ProcessInfo.processInfo.environment
    if hosted {
        try require(environment["GITHUB_ACTIONS"] == "true" && environment["RUNNER_ENVIRONMENT"] == "github-hosted", "expected a disposable GitHub-hosted runner")
    }
    let status = CNContactStore.authorizationStatus(for: .contacts)
    guard status == .authorized else {
        if hosted {
            print("::notice::Address-book import remains open. The ephemeral account has Contacts authorization status " + String(status.rawValue) + ".")
            return
        }
        throw CheckError.mismatch("the designated test user must grant full Contacts access")
    }
    let store = CNContactStore()
    let local = try store.containers(matching: nil).filter { $0.type == .local }
    guard local.count == 1 else {
        if hosted { print("::notice::No single local test container is available on this runner."); return }
        throw CheckError.mismatch("expected exactly one local Contacts container")
    }
    let container = local[0].identifier
    let inside = CNContact.predicateForContactsInContainer(withIdentifier: container)
    let identifiers: [CNKeyDescriptor] = [CNContactIdentifierKey as CNKeyDescriptor]
    let present = try store.unifiedContacts(matching: inside, keysToFetch: identifiers)
    guard present.isEmpty else {
        if hosted { print("::notice::The runner's local contact container was populated. Store rehearsal skipped."); return }
        throw CheckError.mismatch("use an empty local test address book")
    }
    let group = CNMutableGroup()
    group.name = "Converter fixture " + UUID().uuidString
    let create = CNSaveRequest()
    create.add(group, toContainerWithIdentifier: container)
    try store.execute(create)
    var owned: [CNMutableContact] = []
    func cleanup() throws {
        let remove = CNSaveRequest()
        for c in owned { remove.delete(c) }
        remove.delete(group)
        try store.execute(remove)
    }
    do {
        let expected = try JSONDecoder().decode([Expected].self, from: Data(contentsOf: manifest))
        let raw = try Data(contentsOf: input)
        for attempt in 1...2 {
            let incoming = try CNContactVCardSerialization.contacts(with: raw)
            let request = CNSaveRequest()
            let batch = incoming.map { $0.mutableCopy() as! CNMutableContact }
            for person in batch {
                request.add(person, toContainerWithIdentifier: container)
                request.addMember(person, to: group)
            }
            try store.execute(request)
            owned.append(contentsOf: batch)
            let members = try store.unifiedContacts(matching: CNContact.predicateForContactsInGroup(withIdentifier: group.identifier),
                                                  keysToFetch: [CNContactVCardSerialization.descriptorForRequiredKeys()])
            if attempt == 1 {
                try require(members.count == expected.count, "initial group count")
                for fixture in expected {
                    try checkFields(members.filter { $0.givenName == fixture.name }, [fixture], stage: "address book")
                }
                let exported = try CNContactVCardSerialization.data(with: members)
                let reopened = try CNContactVCardSerialization.contacts(with: exported)
                try require(reopened.count == expected.count, "stored contact export")
            }
            print("Local address-book import attempt " + String(attempt) + " exposed " + String(members.count) + " unified group members.")
        }
    } catch {
        try cleanup()
        throw error
    }
    try cleanup()
    let remaining = try store.unifiedContacts(matching: inside, keysToFetch: identifiers)
    try require(remaining.isEmpty, "cleanup did not restore the empty container")
    print("Removed the synthetic contacts and group from the empty test address book.")
}

do {
    let args = CommandLine.arguments
    guard args.count == 3 || (args.count == 4 && ["--empty-local-store", "--hosted-store-if-authorized"].contains(args[3])) else {
        throw CheckError.mismatch("usage: check-apple-contacts.swift <converted.vcf> <expected.json> [--empty-local-store | --hosted-store-if-authorized]")
    }
    let input = URL(fileURLWithPath: args[1])
    let manifest = URL(fileURLWithPath: args[2])
    try checkFile(input, manifest: manifest)
    if args.count == 4 { try checkEmptyStore(input, manifest: manifest, hosted: args[3] == "--hosted-store-if-authorized") }
} catch {
    FileHandle.standardError.write(Data(("Apple contact check failed: " + String(describing: error) + "\n").utf8))
    exit(1)
}
