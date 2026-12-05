// The one fixed Tailored Resume template. Every value comes in as JSON data in `sys.inputs.data`, so text from the
// Master Resume is always set as plain text, never read as Typst markup.
#let data = json(bytes(sys.inputs.data))

// How many pages the resume runs to, for Tailoring to check it fits on one.
#context [#metadata(counter(page).final().first()) <pages>]

#set document(title: data.name + " Resume", author: data.name)
#set page(paper: "a4", margin: (x: 1.7cm, y: 1.5cm))
#set text(font: "Libertinus Serif", size: 10.5pt)
#set par(leading: 0.55em, spacing: 0.75em)
#set list(indent: 0.4em, body-indent: 0.5em, spacing: 0.5em)

#let section(title) = {
  v(0.5em)
  text(size: 11pt, weight: "bold", tracking: 0.05em, upper(title))
  v(-0.75em)
  line(length: 100%, stroke: 0.5pt)
}

#let heading-row(left, right) = grid(columns: (1fr, auto), column-gutter: 1em, left, right)

#align(center)[
  #text(size: 18pt, weight: "bold", data.name)
  #v(-0.4em)
  #data.contact.join([#h(0.4em)·#h(0.4em)])
]

#section("Summary")
#data.summary

#if data.experience.len() > 0 {
  section("Experience")
  for job in data.experience {
    heading-row([*#job.employer* #h(0.3em) #job.title], job.dates)
    if job.location != none { v(-0.5em); text(style: "italic", job.location) }
    list(..job.bullets)
  }
}

#if data.projects.len() > 0 {
  section("Projects")
  for project in data.projects [
    *#project.name*: #project.text \
  ]
}

#if data.education.len() > 0 {
  section("Education")
  for school in data.education {
    heading-row([*#school.institution* #h(0.3em) #school.degree], school.dates)
    if school.grade != none { v(-0.5em); school.grade }
  }
}

#if data.skills.len() > 0 {
  section("Skills")
  data.skills.join(", ")
}
