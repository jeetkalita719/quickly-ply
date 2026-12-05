// The one fixed cover letter template. Every value comes in as JSON data in `sys.inputs.data`, so the drafted letter
// is always set as plain text, never read as Typst markup.
#let data = json(bytes(sys.inputs.data))

#set document(title: data.name + " Cover Letter", author: data.name)
#set page(paper: "a4", margin: (x: 2.2cm, y: 2cm))
#set text(font: "Libertinus Serif", size: 11pt)
#set par(leading: 0.65em, spacing: 1.1em)

#align(center)[
  #text(size: 18pt, weight: "bold", data.name)
  #v(-0.4em)
  #data.contact.join([#h(0.4em)·#h(0.4em)])
]

#v(1.5em)

// The letter's paragraphs, as it was drafted: one per blank-line-separated block.
#for paragraph in data.paragraphs [
  #paragraph

]
